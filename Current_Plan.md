# SRPSS | Current Plan

Live, ordered work only. `[ ]` work remains; `[~]` a candidate exists but is unaccepted (awaiting validation, never an
implicit pass). Remove completed work; retain only extremely brief, useful native-core reference boxes. Durable contracts live in
`Spec.md` / `Docs/` (Reference, Architecture, Guardrails, Guides); rejected mechanisms in `Docs/Historical_Bugs/`. This
is not a changelog. Deferred, unadmitted ideas live in `Future_Work.md`.
**Operator sequencing (4 Dec, latest):** first close the Windows frozen-product native-core packaging/fingerprint
candidate at the blocker below; do not redesign it if the landed candidate passes its hostile controls. In parallel or
immediately after that bounded closure, run the read-only Settings border experiment below because it can settle a
later UI choice without touching production. Then proceed directly to **Settings persistence in proportion to the
change** (step 7 / item 6, retaining its Studio prerequisite and L0-L7 contract) before resuming the older
optimisation queue. The admitted Linux native-core/WSL2 port slice is complete and no longer orders this plan;
residual Linux distribution/provider work remains in `Linux_Plan.md` and cannot displace Settings. Spectrum smoothing
and reactivity proofing are accepted (operator, 1 Dec). Existing live/visible/load holds for other work and the 95%
usage checkpoint remain.

**Product sequence (23 Nov, reordered 29 Nov):** the Vulkan-native core and the flip are done (operator,
29 Nov); now the needed fixes and the optimisations, then a substantial operator-reviewed quality-of-life phase, then Reactive Liquid / Audio Melt Pool and Concrete Rain, **before
reconsidering SMP**. SMP is
deferred in `Future_Work.md` §2.5 and its complete plan 02; nothing starts merely because NF or a native primitive
lands. Independent current-product material/theme work, M4 Unified Appearance Theme and Theme Studio stay
active. **Cross-profile live Settings** is also an admitted **post-Theme-Studio QoL**
milestone, not SMP work. Preserve SMP-compatible architecture without allocating SMP implementation work.

## 0. Scope and rules

**Windows frozen-product native-core packaging closure — FIRST (operator, 4 Dec):** the large packaging defect was
real: frozen Windows products could be built without the native core. Commit `b73c0c9b3` is the current working
candidate, not a reason to redo the fix: native placement now precedes Nuitka, the product executables are probed,
and the native bytes participate in frozen fingerprints. The previous agent ran out of usage during this repair, so
close the unguarded edges before trusting it.
- Landed 4 Dec (agent `aa60d98b3f2d1a632`, commit `308b08152`): the candidate was sound in its core. Closed on top
  of it: the product probe runs with `release/native_module` and the build-tree copy hidden and restored, and refuses
  a core loaded from outside the product's own runtime root; one probe report per product
  (`native_core_frozen_probe_<product>_<token>.json`); the receipt validator requires that isolation;
  `frozen_build_audit` refuses a missing, stale or planted build-tree copy and a staged core that does not match
  its manifest, and records the core's hash in the frozen receipt; a static test pins that neither installer reads
  `native_module`. Every control was run and failed on the pre-change code; the lead reran the focused files on the
  merge and saw the audit refuse this checkout's missing build copy.
- [x] Final receipt (lead; batch of 4 Dec, token `20261204_232755_462194`, commit `19641a94`): one GitHub Windows batch, Screensaver + Dashboard, from the merged `main`. It must show,
  per product report: `ok` and `frozen` true; `module_sha256` equal to that job's native manifest hash;
  `isolation.hidden` containing `release/native_module` and `isolation.restored` true; every `products[]` entry with
  `artifact_sha256` equal to the manifest hash and `probe.module_path` inside `probe.runtime_root` (Screensaver:
  primary and Diagnostic companion, root under `...\SRPSS\onefile\<20-hex>\`; Dashboard: root `release/dashboard`
  and its `rendering/native` core with the same hash). The frozen audit receipts carry `native_core.sha256` equal to
  `build_copy_sha256` and to the manifest hash. First real exercise of renaming `release/native_module` on a
  runner: a held handle fails the step loudly and restores.
  **Passed 5 Dec**, every line above checked by the lead against the runs' own files (Screensaver run
  47428873776 re-downloaded, Dashboard run 47428901268): both reports `ok`/`frozen`, hashes equal to each job's
  native manifest, `release/native_module` hidden and restored on the runner, Screensaver and Diagnostic loaded
  the core from `...\SRPSS\onefile\306b8c4d0e8ed43c59f0\`, Dashboard from `release/dashboard`, the published
  local files byte-equal to the runs'. Both installers rebuilt (00:55, 00:57). Receipts:
  `.artifacts/evidence/packaging/20261205_closure_batch/`. The batch task's "exit 1" was the lead's wrapper
  reading its own log after a source run had emptied `logs/` (the box below); the runner exited 0.
- Noted, no action: the Screensaver and Dashboard jobs each build their own native core and the two differ by
  hash (`84eef1b7`, `10da7dc1`), so the build is not byte-reproducible and local `release/native_module` is
  whichever job published last (the Dashboard's). Each product embeds and proves its own.
- Side defects: `scripts/venv/build_native_core_probe.ps1` is orphaned yet pinned by content assertions in
  `tests/test_native_module_build.py` (goes with the gitpack agent's pass over the build tools); the product probe
  and a concurrent retrieval that swaps `release/native_module` can race (one batch at a time is the rule).


**Build output: `release/gitpack` (operator, 4 Dec; agent `ae6cbc6e5c08951ae`, a fresh Sonnet 5.5 Medium agent, because the packaging agent
ended over 200k; it also takes the two publication gaps the packaging audit reported, same owner):**
- [x] Build evidence does not survive a source run (landed 5 Dec, merge `0dd8db4f9`; agent `a14cb316e658bb832`, Sonnet 5.5 Medium): every source
  launch of the product deletes every file in `logs/` (`clear_logs_for_fresh_start`, `core/logging/logger.py`), and
  `logs/` is also where a batch's receipts land (`build_evidence_<job>_<token>.zip`, the per-product probe reports,
  `build_runner_*.log`, the frozen audit receipts). Two launches at 00:05 and 00:13 during the running batch removed
  the Screensaver's retrieved receipts and the lead's batch log; the evidence chest archives do not hold them. The
  installer input guard reads those zips, so after any source run it would refuse every installer compile. Fix at
  the build tools' one reports location (the retrieval destination and its readers: Build Runner, the installer
  guard, `github_remote_build`, docs): batch receipts live in a build evidence folder the product never clears;
  the product's fresh-start clear is not taught a list of build file names. Negative control: a fresh-start clear
  on a tree holding receipts leaves them and the guard still passes. A fresh Sonnet 5.5 Medium agent, after the
  gitpack branch merges (same files), before the next installer build.
  - Operator's condition (5 Dec): "As long as new builds clear the old build logs so we don't have an endless
    messy build up." So the start of a batch clears that folder's receipts for the jobs it is about to build
    (a job not in the batch keeps its last receipt, which the installer guard still needs); nothing in it is
    kept by date or count, and no second cleanup owner or timer exists. Test: two batches in a row leave one
    receipt set per job, the newest.
  - Landed: receipts live in `build_evidence/` at the repository root (one definition,
    `tools/build_evidence.py` `build_evidence_dir`); `clear_job_receipts` runs at the start of a batch for the
    selected jobs only, matching names exactly so `screensaver` never clears `screensaver_installer`; the old
    keep-by-count pruning is removed. A local PowerShell worker still writes its raw reports to `logs/`, and the
    evidence ZIP bundles them. Inside the GitHub artifact the reports stay `logs/<name>` (retrieval validates
    those names). 199 build-tool tests pass on main.
    Live check (lead, 5 Dec, download only): `recover` re-retrieved both products of the 4 Dec batch into
    `build_evidence/`, validated and published them, and the installer guard then passes for both installers.
- [x] (landed 5 Dec, agent `a00573a4f1d442e4d`: evidence files are listed as `build_evidence/<name>`, the evidence ZIPs themselves are left out like every ZIP, the automatic post-run archive is unchanged) The evidence chest's "Build" quick-select (the Foundry tool's log-archive tab, `_set_profile` and
  `collect_log_files`) still looks for `build_runner_*.log` among the loose files of `logs/`, where they no longer
  are (lead, 5 Dec, from the receipts agent's report). It lists and bundles the build evidence folder's files for
  the Build profile, through `build_evidence_dir`, never a second path constant; the non-build profile is
  unchanged. Focused test with a temporary tree; no window shown. Sonnet 5.5 Medium, cheap slot.
- [x] `release/native_module` is last-writer-wins: each product retrieval overwrites it with that job's own compile
  of the core, so the folder can disagree with the product beside it (seen in run `20261204_001147_228122`). Only
  the native target publishes `release/native_module` locally; a product retrieval keeps its carried copy in the
  staging artifact and its manifest. Grep every local reader of that folder first (the local Build Runner modes
  build from it) and report any that needs a product's copy.
- [x] Installer input guard: before ISCC, the installer's input files are hashed and compared with the batch's
  validated evidence (`logs/build_evidence_<job>_<token>.zip`, `published_artifact.sha256`); a mismatch refuses the
  installer compile. One check at the existing installer step of Build Runner, with a negative control (a swapped
  input byte).
- [x] After every operation of a build batch has finished (compile, validation, probes, installer compiles), the
  items the operator normally publishes are moved into one flat folder, `release/gitpack`: the Screensaver and
  Dashboard Windows installer executables, and for Linux the Dashboard's tarball, DEB and AppImage only. The Linux
  Screensaver is never collected (operator: "I do not publish the linux screensaver because wayland is hostile to
  screensavers generally"). Nothing else lands there.
  - One owner: the existing publication step of Build Runner / `tools/github_remote_build.py`, as its last stage; no
    second copy script. The set is declared once beside the target definitions, by artifact kind, never by a
    hard-coded versioned file name.
  - It runs only after everything else succeeded, so it can never feed a validator, probe, manifest or installer
    input; before choosing move over copy, grep every reader of the source locations (validators, the installer
    gate, `--retire`/cleanup, docs) and report any that would break on a moved file instead of patching round it.
  - A batch that built only some products moves only what it built and leaves earlier `gitpack` items of the other
    products alone; an item being replaced is replaced whole (no half-written file), and a failed batch moves nothing.
  - Tests with temporary trees and fake artifacts: the full set, a partial batch, a failed batch, the Linux
    Screensaver excluded, and a negative control that fails when the stage runs before validation. Docs:
    `Docs/Guides/GitHub_Remote_Build.md` and the Tooling row. Gate: focused build-tool tests only, no build.
- Landed 5 Dec (merge `8af39a08c`; worktree retired): the three boxes above, and the orphaned
  `scripts/venv/build_native_core_probe.ps1` removed. Lead audit found one defect and fixed it on the branch:
  a refused final rename deleted the only copy of the new item; it now goes back to where it came from
  (`test_a_refused_replace_puts_the_new_item_back_where_it_came_from`). 83 focused tests pass. The guard was run
  on the real 4 Dec receipts: Dashboard passes, Screensaver is refused for lack of evidence (wiped by a source
  run), which is the open box above and now blocks the next Screensaver installer compile. Not yet exercised by
  a real batch (frozen builds are rare by the operator's rule): the first one is the live check.

**If you are the lead (orchestrator):** read `Docs/Guides/Orchestrator_Handbook.md` before anything else, and run `tools/agent_handover.py` to see every agent worktree, its journal and its unmerged work. Agents read `Docs/Guardrails/Agent_Worktree_Rules.md`, then their item here.

**Accepted baseline (not live work):** original Bubble, Extruded Bubble, Neon Lake (`shockwave_grid`),
Oscilloscope, Spectrum/Rainbow Ghost, Voxel Sphere (`sphere`), source routing, transitions and Foundry launch buttons. Reopen an accepted
area only for a concrete new defect; deferred or unadmitted work belongs in `Future_Work.md`. Historical recovery
IDs, completed gates and rejected mechanisms belong in source control or their focused historical/investigation docs,
not in this working plan.

**Rules:** one Settings/capability/CUSTOM/render/lifecycle owner and the sole Visualizer logical clock. No new
floor, capture/DSP, renderer-side simulation, timers/polling or camera-following replacement populations. Preserve
authored presets (mutable, never test-pinned), BTF, accepted timings, parallel work and strict retirement barriers.
CLI/sidecars, never environment-variable configuration. Smallest meaningful focused test per change; the
balanced, two-worker chunked suite only at milestones; file-isolated execution is opt-in diagnosis,
not a routine agent gate; GitHub native-module builds have standing operator authorization (30 Nov), while frozen
product builds/installers still need a request. The operator explicitly authorized both Linux frozen product builds
on 3 Dec, and subsequently requested a full background GitHub Windows build plus Linux products changed since
their previous build. This authorizes that batch and its existing installer pipeline; it does not authorize
visible/load runs or publication. Visual work is judged on rendered pixels against
its target (`Docs/Guides/Visualizer_Visual_Tuning.md`), and any claim of "fixed" needs the failure reproduced first.

**Temporary degraded-agent safety override (operator, 4 Dec; supersedes older model labels while active):** Opus 5.5
is not trusted to reinterpret architecture. It may implement only bounded, pre-decomposed slices whose brief names the
canonical owner, invariants, permitted boundary, negative controls and stop conditions. It does **not** autonomously
rewrite storage/lifecycle/concurrency architecture, bulk-delete/rename a subsystem, change migration semantics, relax
a proof/tolerance or invent a new SSOT to make a task pass. Before handoff it rereads its owning plan box, inspects its
own diff, runs the smallest focused tests plus every named negative control, searches callers/owners for a duplicate
path, and reports exact changed files and evidence; an unresolved assumption is reported instead of guessed through.
For Settings/storage/lifecycle slices, the lead or a Sonnet agent independently audits that receipt and reruns the
negative controls before merge. Sonnet is preferred for bounded implementation, source inventory, test design and
independent audit when it can genuinely carry the slice. Haiku is mechanical support only: caller/inventory sweeps,
doc/plan consistency, running already-defined checks and evidence-receipt comparison. A Haiku **order steward** may
reread `Current_Plan.md` plus `tools/agent_handover.py` before dispatch/merge and flag sequence, hold, scope or invariant
drift; it has no architecture, acceptance or merge authority. This is a guard against model degradation, not a reason
to bloat every task or repeat the full suite after every edit.

**Linux compatibility:** the admitted native-core/WSL2 port slice is complete (operator, 4 Dec). The native module,
transport and worker were verified; the frozen products, DEB/AppImage paths and packaged identity were exercised; and
the product ran visibly under WSLg/software Vulkan. [`Linux_Plan.md`](Linux_Plan.md#2-ordered-checklist) remains the
sole owner of residual Linux distribution and narrow provider/functionality work (for example Flatpak/FUSE/release
integration or provider-specific verification), but none of that is a global gate for Settings. **Windows continuity
at every merged checkpoint, including an interrupted task**, remains binding
(`Docs/Guardrails/Linux_Compatibility.md` §1, §5, §9). New platform-facing work (power, display, input) still ships a
basic Linux path or an explicit inert one alongside the Windows path, so it never needs its own Linux audit later
(operator, 5 Nov).

**Architecture checklist:** `Docs/Reference/Architecture_Checklist.md` (the 6 Nov audit, verified against source on
7 Nov: 16 items with severity, reward, effort, owning boundary, fix, regression bar). Its Tier 1 (AC-01 Settings tab
registry, AC-02 Visualizer host binding, AC-03 application-service tier) is the prerequisite work for step 7 below
(AC-01's contract: `Docs/Architecture/Settings_Bucket_Persistence_Contract.md`, "Tabs and pills: one registry"). The
items promoted to run soon are in §3. Nothing else in it is admitted until it appears here.

## 1. Order of work (strict)

Live checklist: every open step is its own box; landed boxes are deleted at merge; keep `[~]`
validation steps and open side defects. **Load runs:** game60 at most 10 minutes in total, started by the lead only
after the operator's yes on a question card; agents never start load (invisible checks without load, at most 3 min); the operator's own running load is not a load run and is measured under (`Agent_Worktree_Rules.md`).

**State (29 Nov):** native and registered on Vulkan: Spectrum, Spline Curve, Bubble, the Oscilloscope, Waveform,
Extruded Bubble, Neon Lake, Extruded Spectrum and Sphere; the background family (presenter, backdrop, all 28 transitions) is
native on both APIs and its Python route is deleted (N5.2h). Sphere, the last port, is native and registered (T and
C pass on both APIs). Every port and
optimisation is proved by one method, `Docs/Guides/Native_Parity_And_Timing_Proof.md` (layers L, P, T, C); per-mode
tools are named in each mode's own guide.

**Order (updated 4 Dec; the only global order in this plan; each step says why it sits there).**
The remaining promoted order is **Windows packaging closure → step 7 Settings persistence**. The Settings border
experiment is an early read-only decision aid and may run beside the packaging closure; it never delays a green
packaging receipt or mutates production. Keep the Settings flow contiguous once implementation begins. The admitted
Linux port is complete and no longer appears in this order. The intermittent cursor report is on the Watchlist after
its automated fix (operator, 2 Dec). Further mode fixes use the accepted reactivity reference sets for affected-case
comparisons. Step 7 retains its Studio prerequisite. The older step 6/8 parallel queue resumes after this promoted
sequence; their live checklists and proof budgets are below. Operator, 29 Nov:
"The flip is done and a live compiled run is not on the cards till I say so. What we're doing now are fixes that are
needed ... and the optimizations because they are significantly needed. 90% Gpu usage is not a shippable screensaver,
dashboard or SMP." The 29 Nov standing step 6/8 arrangement is side by side: step 8 takes the slots it can use and
step 6 and the needed fixes (the NF residual defects below, the N5.x residuals that are real faults) take the rest.
The 1 Dec promoted sequence supersedes their earlier precedence over step 7; resume the residual parallel queue
after Settings, with no unrelated work displacing the promoted sequence. No
frozen build, live or load session is a gate for any step; one runs only when the operator calls it. Work is never
put off because other load is running: a take under load is the real-life case, recorded with its conditions.

5. Done: the flip (Vulkan the default, OpenGL selectable; the backend setting landed 29 Nov).

The Qt 6.12.1 wheels are published; the operator directs the coordinated runtime/SDK bump and deferred Vulkan
verification now (N0.6 below), with the remaining desktop validation kept at N0.6.

6. **Remaining mode-switch first-frame gaps.** The gradual native pipeline warm-up and drawn-frame reveal landed
   (ABI 53); do not repeat their implementation. Attribute the remaining GUI resource preparation and route waits:
   Shockwave Grid's basin mesh, Waveform's floor PNG/slope decode, and Waveform's reduced draw rate. Use
   `Docs/Future_Work/Native_Core_Vulkan_Audit.md`, the operator-session I/G6 findings, and N5.4's timing box below.
   - [ ] Reproduce the remaining swap gap with the same recording/settings; separate GUI resource work, route wait
     and native preparation before changing an owner. Cadence, swap interval and the Quick pacer remain untouched.
7. **Settings persistence in proportion to the change** (item 6's box; the Visualizer in its own file; operator:
   after the Studio; 4 Dec: immediately after the Windows packaging closure, with the early border experiment free to
   run before/alongside it). Designed for L0-L7 from the start (operator, 29 Nov): the store change must not be redone
   there. It touches every profile: proved by its tests and an invisible saver check; a compiled run only when the
   operator calls one.
8. **The optimisations (latest promoted sequence above first; residuals alongside step 6 afterward)**: the Vulkan path's CPU cost (the Performance box), further measured GPU work, the general
   optimisation gates, the json and per-key settings residuals step 7 does not remove. GPU use per mode at 4K fullscreen is a
   headline figure here (operator, 29 Nov): on the RTX 4090 Neon Lake about 90 %, Bubble 88 %, Extruded Bubble 95 %,
   Waveform 30-60 %, "absolutely mammoth figures for a 4090". Every take records the saver's GPU % and GPU ms per frame
   (`usage_sampler`'s engine counters, as `preflip_pack` does) next to fps, and each mode gets a GPU budget box with
   its own root cause (Bubble's 88 % first: it is the least expected). Operator, 29 Nov: no live or load session now ("pageantry",
   optimisations are known to be needed); first a targeted 4K measurement of every mode through the scripts, then the
   optimisation plan. Each optimisation passes fast checks: its fidelity (native before against after by stored
   digests, touched layers only) and reactivity; the full reactivity check runs once per mode, after all of its
   optimisations pass, as the reactivity store compare against stored hashes (operator, 29 Nov: fast checks, never
   several 60 s songs redrawn pixel by pixel and inspected).
9. **The shared spec-to-Studio translator** (item 9), and with it the Studio and mode tweaks in the same adapters: the
   Keep View / Save Camera ruling, Oscilloscope legibility, Bubble's brightness headroom. Before the first new mode's
   Studio, which is then only its bucket map and extras.
10. **The QoL round** (item 9's QoL paragraph): the remaining operator defects and priorities, with 1B.8's
    cross-profile Live Settings milestone after M4 / Theme Studio. Operator, 29 Nov: as much as possible lands
    before the new modes, because each new mode holds whole cycles on its own.
11. **The other new primitives and the approved integrations**, before or after step 10 as slots allow, always before
    step 12 (8.19 Decay wobble, operator-gated, lands after step 10 and before step 12): N6 and N4's unconsumed items, the new modes' own primitives first (Melt Pool: N6.7 mesh shaders, N6.1
    surface field), and item 8b's N4 / N6 integrations once each host mode's native parity and Studio are accepted.
12. **New modes: Reactive Liquid / Audio Melt Pool, then Concrete Rain** (item 9, section 7), last because each is
    a large task, and only after step 10's L0-L7 Transactional Live Settings (1B.8, operator, 29 Nov) has landed. Then the operator decides when SMP is considered.

**Early decision experiment — Settings borders (operator, 4 Dec; read-only, no production change):**
- Rendered 4 Dec (agent `a1fd811956dffb612`; `tools/settings_border_experiment.py --label X` reruns it): four themes
  (Matte Graphite, MSN Buddy Cloud, Amber Smoke, Alpine Observatory) x baseline / borders removed / subtle (border
  alpha x 0.3), page Widgets > Steam > Achievement Pulse > Appearance, 1280x760 at ratio 1, with a sheet, a diff mask
  and three 3x crops per theme in `references/settings_border_experiment/` (ignored by git; `README.md` and
  `report.json` hold the theme ids and overrides). Decision references only, never goldens.
- Decided (operator, 4 Dec, from the references): "having an optional Borderless Settings button would be valuable.
  When we do theme unification it will be Borderless Settings and Borderless Widgets. Because they are long names
  they should be two lines in one button, neatly and stylised."
- [x] **Borderless Settings** (agent `aaa55cd0be1cdab51`, Sonnet 5.5 Medium, dispatched 5 Dec; optional, off by default, so today's look is unchanged until it is pressed): a toggle
  button beside the existing Borderless control's home on the theme pages, removing the decorative window, panel,
  sidebar, bucket-header and control borders of the Settings dialog through the theme/style owner (the experiment's
  "removed" overrides are the starting set). Connector rails stay. It is a stored setting with a canonical default,
  applied live with a fade, never a second theme or a per-theme fork.
  - The button label is two lines inside one button ("Borderless" over "Settings"), centred and styled as one shared
    two-line button treatment, because the unified page will carry "Borderless Settings" and "Borderless Widgets"
    side by side (M4 box "Borderless on the one unified theme page"); the existing Borderless control takes the same
    treatment and its widgets meaning then.
  - Prerequisite inside this box: connector rails and the bucket header border share one theme key
    (`bucket.open.border`), so they are separated first; stroke widths are hard-coded where the overrides reach.
  - What the references show must be handled, not accepted (lead, 4 Dec): with borders simply removed, combo and
    spin boxes lose their whole shape on the dark themes (the value reads as loose text; only the spinner dots
    remain) and the window loses its edge against a dark desktop. Borderless controls therefore keep a readable
    field (their fill), judged on all four reference themes; the native window frame and popup/tooltip borders were
    not captured offscreen and are checked on the real dialog.
  - Proof: `tools/settings_border_experiment.py` reruns the same pages with the real setting on and off; lead pixel
    review at 100 % and 150 %. After the control alignment box, which changes the same shared controls.
  - Landed 5 Dec (merge `771babb34`, worktree retired): key `ui.settings_borderless` (default off), projected in
    `ui/settings_surface_composition.py`; rails on their own role; `ui/widgets/two_line_button.py` (lighter smaller
    first line, the row one band); stepper dots and combo knob keep a 3.0 floor on every moved field fill. Capture
    tool `tools/settings_borderless_capture.py` over the operator's dark and bright wallpapers; evidence
    `.artifacts/evidence/settings/borderless_settings/20261205_wallpapers/` (four themes, off/on, 1x and 1.5x).
    Lead review of the captures: fields readable on all four themes, off state unchanged.
  - Side defect fixed in the same merge (lead): a bucket header ate an ampersand as a mnemonic ("Connection
    _Privacy"); `BucketToggle` now draws and measures it (`tests/test_bucket_toggle_title.py`).
- [x] Borderless Settings, what the offscreen captures cannot show (lead, on the real dialog over both wallpapers,
  with the next real-dialog check; no agent): the native window edge against a dark desktop, popup and tooltip
  borders, real Glass/Mica/Frosted blur. Decided (operator, 5 Dec: "Drop shadows are valuable but operator
  gate/verify only when absolutely neccessery"): the drop shadows stay when borderless. The lead judges, on the
  same real-dialog check, whether a navigation button or card whose fill is fully transparent needs a faint fill
  so its shadow has a body above it, and settles it inside the existing design principles without an operator gate.
  Done 5 Dec on the real dialog on D1 (Matte Graphite, Amber Smoke Glass, Alpine Observatory Mica, Pearl Blush
  Frosted; off and on, tooltip, Steam page, combo popup; 40 grabs, scratch only, they show the operator's desktop).
  The backdrop window sank under the operator's browser, so the grabs are over a varied real desktop, not the two
  wallpapers. Judged: real blur holds on Glass, Mica and Frosted; the window edge reads without a border on a dark
  desktop; a navigation button with a transparent fill reads as a soft slot and needs no faint fill. Defects found
  go to the box below.
- [x] Borderless and light-theme defects from the real-dialog check (operator watched D1, 5 Dec: "Light theme filter
  box looks like a double, can the borderless settings have a much more curved border radius? Also boxes like font
  seem much wider."). Sonnet agent `ac696229b3597a22d`, merged 5 Dec (`11ee91b93`); lead reviewed the captures
  over both wallpapers (Pearl Blush off and on, Matte Graphite, Alpine Steam page at 1.5x); evidence
  `.artifacts/evidence/settings/borderless_settings/20261205_radius/`.
  - Doubled filter field: `QGraphicsDropShadowEffect` casts the widget's whole painting, so under a translucent
    fill (every light theme) the shadow of the text and box showed through. Fields, pills and bucket controls now
    cast from the body's shape only, outside it (`ui/widgets/control_shadow.py`); navigation icons keep the old
    effect. Accepted by the lead: bordered pixels of translucent buttons change by the same route (their text
    shadow is gone too).
  - Rounder borderless corner: one source, `settings_corner_radius` in `core/settings/surface_borders.py`
    (`BORDERLESS_RADIUS_SCALE` 2.0, capped at half height where a style sheet draws it), for the window, sidebar,
    panels, buttons, bucket headers, list frame and rows, popups, tooltip and the cast shadows. Bordered state
    unchanged. The scale is the one number to raise if the operator wants rounder still.
  - "Boxes like font seem much wider": no growth off to on (combo 142x61, Font combo 325x61, stepper 149x49,
    filter 356x46 at 1x). The operator meant the Font box against its neighbours (5 Dec: "we have the entire
    matching thing being our goal, as long as we don't clip or cause artifacts"). Fixed by the lead, `edcbe2aec`:
    a Font box is as wide as the family it shows plus the style's padding (115 px for Inter beside a 127 px
    neighbour, was 325: the longest installed family), follows a load made with its signals blocked, and its list
    keeps the width it had (every family whole). Two tabs pinned a 220 px floor on it (Steam, System Stats),
    removed; the whole-dialog width guard never saw them because those pages are built lazily.
    - [x] The whole-dialog guard in `tests/test_control_alignment.py` builds every lazy page and every
      Visualizer mode body before it checks. Agent `a58a63251c4abc36a` (Sonnet), merged 5 Dec, retired.
      - 23 pinned minimum widths removed from the Widgets tab: 7 boxes shrink to their content (the largest
        change is the four Display boxes, 120 to 101 px), 16 pins were no-ops. The agent looked at each changed
        page before and after: nothing clipped, overlapping or moved. Evidence:
        `.artifacts/evidence/settings/control_widths/20261205_pins/`.
      - One rule for a box fed with user data (`StyledComboBox.use_bounded_width`): a fixed character count
        wide whatever it holds, and its list opens wide enough for the longest entry, capped at the screen
        (`widen_popup`, shared with the Font box). The Steam pinned-game box uses it (a 120-character title
        made it 1333 px on a 1280 px dialog). Lead's additions: 20 characters, and the list drops an old wide
        width when the entries get shorter (test fails without it).
        - [ ] Not viewed at 20 characters (the agent viewed 28: 384 px); the list's width for a long title was
          measured only at the offscreen screen cap. Look on a real window when Display 1 is free.
      - Artifact-paths contract green: six capture and probe tools publish through the layout (each run once,
        exit 0); seven packaging tools and three icon writers whose outputs CI and the build scripts consume
        are on the allowlist with the caller named.
  - No material (`off`): the window body paints the shell colour opaque under everything; the shadow margin stays
    translucent (alpha 255 in the body, 1 in the margin, with a negative control).
  - Tooltip: the two Borderless tooltips are rich text and wrap (239 px). The agent could not reproduce the
    single unwrapped line offscreen, so that is fixed by construction, not shown against the fault.
  - [ ] Not yet seen on the real dialog: the tooltip wrap and the opaque Matte window. (The corners, casts and
    combo lists were seen on Display 1 on 5 Dec, below.)
  - Settings look, round 2 (operator, 5 Dec): done, merged `a768aaa84`, lead's real-window fixes `5fab0b104` and
    `39598f318`. Agent `a2d45788f9e6ca2b2` (Sonnet), retired. Evidence:
    `.artifacts/evidence/settings/borderless_settings/20261205_look2/` (offscreen, before and after) and
    `20261205_look2_real_window/` (Display 1, three themes, both wallpapers, bordered and borderless).
    - Jagged corners and the "second box" were one cause, and the lead's clip reading was wrong: Borderless makes
      the decorative border transparent, a style sheet fills only to the middle of a non-opaque border, and the
      cast was still cut from the full rectangle, so a ring of bare backdrop sat between fill and cast. The cast
      is now the bordered cast (same offset, far edge, colour) cut by the visible fill, in both painters
      (`fitted_cast_path`, `fill_band` in `ui/widgets/control_shadow.py`). No theme or shadow token changed.
    - Combos, both modes: the cast fell from the widget rectangle, which is taller than the drawn pill by the
      style's margins (about 8 px); it now falls from the visible frame (`visible_body`).
    - Combo list: the popup window gives up the native drop shadow and is frameless, the view's border only
      reserves the width, and one stroke (`ComboPopupOutline`) draws the outline at the field's border width.
      The frameless flag and the solid surface (`@@solid:` macro) are the lead's: on the real window the list
      kept an opaque black backing outside its rounded shape (black squares, large in Borderless). An offscreen
      grab has no window backing, so a popup change is judged on a real window.
    - Selected list row: its accent line is the left border and curved with the rounder Borderless row (operator,
      5 Dec); the row's left corners are now square, the line straight.
    - Found by the same real-window run, the lead's own Font fix: the Font list grew by the difference on every
      open (418 to 2964 px), because a fixed width outlives the popup. The width is now absolute, with a
      repeated-open test that fails on the old code.
    - The operator's installed Dashboard was running topmost on Display 1 during the check; a real-window capture
      must raise its own windows above it (done in the scratch driver) or it grabs the Dashboard.
    - [ ] The Studio chrome cast (`ui/studio/chrome.py`) still uses the unfitted `cast_shadow_path`. Check when
      the Studio is next captured in Borderless.
  - Settings look, round 3 (operator, 5 Dec: "the captures DID show the issues that I pointed out to you. I saw
    these in the captures myself. YOU and Sonnet did not look at them properly"; "those combobox dots/circles
    in those captures are misaligned as well"): done by the lead, `0ca6738be`. Evidence:
    `.artifacts/evidence/settings/borderless_settings/20261205_look3_fields/` and `20261205_look3_dots/`.
    - The miss was the lead's: round 2's captures were judged at reduced size, and the agent's note that
      `_body_radius` assumed pills was parked instead of read as the cause. Rule (already in memory, broken
      here): every capture is judged at 3x or more on the area the operator named, both modes, both wallpapers,
      before anything is called done.
    - Corner slivers under Borderless fields: the cast was cut as a pill (half the height) while the style sheet
      draws 14 to 20 px. One source now: `FIELD_RADIUS_PX` in `ui/tabs/shared_styles.py`, read by the sheets
      (`@@fieldradius:` macro) and by the cast (`field_radius_px`).
    - Combo dot: it was placed from the widget rectangle less an offset guessed from the width (about 2 px low
      on a narrow combo, 1 px high on a wide one). It is centred on the visible body. The test fails on the old
      code.
    - Found at zoom, not reported by anyone: the spin-box dots and the combo knob vanished into the field in
      many themes (dot authored in the field's own colour; Burgundy Mint in both modes, Alpine Observatory and
      Pearl Blush bordered). The resting dot now keeps the 3:1 non-text floor against the resting field fill in
      both modes, by the least move; hover and pressed colours stay the theme's own (the authoring-identity
      test stays green). 109 of 200 theme and mode pairs moved.
    - [ ] Not rechecked on a real window (Display 1 was held by the L1 agent); geometry and colour only, no
      popup involved. Look once when Display 1 is next free.
    - [ ] Not run: `tests/test_settings_*` as a whole after this merge (the agent's broad run was stopped at
      55 %, its failures unread). With the next chunked suite.
- Side defects: `test_a_latched_button_reads_clearly_inset` and
  `test_real_link_button_uses_state_ink_for_checked_text_and_lock_icon_offscreen` (4.48 against 4.5) failed in the
  Borderless agent's related-files run but pass alone and after the dialog tests the triage agent tried
  (`a76124ef3137152b2`): order-dependent, predecessor unknown. Watchlist: reopen with the chunked suite's log
  naming the test that ran before them; the 4.5 floor is not touched. `D:\Temp\Scratch\SRPSS\worktrees` holds five `agent-*` folders of worktrees
  that no longer exist (not made this session; list and ask before removing).


Throughout: the primitives track (N4's unconsumed items, N6; N4.f2 then Expanded Visualizer M6) takes a free High
slot and never holds the flip; its new primitives all land before step 12. Everything else (Item 1, sections 1B, 1C, 1D, 1A, hygiene) is backlog: a slot takes
from it only when no step above can use that slot (operator, 15 Nov: native core first in every slot); within a
backlog section its own internal order holds.

**Step 8's optimisation plan (the 4K survey of 29 Nov, `.artifacts/evidence/native_core/gpu_4k_survey/20261129_survey/`,
`findings.json`).** Vulkan, Display 1 (60 Hz), the expanded card at 3840x2160, GPU ms a frame (median): Neon Lake
6.73, Extruded Bubble 6.69, Bubble 5.23, Waveform 3.93, Spline Curve 1.40, Oscilloscope 0.66, Spectrum 0.26, Sphere
0.14, Extruded Spectrum 0.08; the canonical card costs 3.5-4.5x less for the heavy four. The hole is architectural,
not one mode's (operator, 29 Nov: "a huge architectural hole/leak in our performance"): each heavy mode draws its
whole scene at full 4K at a cost a 4090 should not need, Neon Lake into a 4x-multisampled target with three colour
outputs. **Off limits (core rule; operator, 29 Nov: "do not fuck with refresh rate or visualizer cadence"; Spec.md
"Do not improve counters by reducing authored cadence"; `Performance_Optimization_Contract.md` "Quick presentation
authority"):** the Visualizer's 90 Hz logical cadence, its publication and wake, the swap interval, vsync and the
Quick pacer. The cost is cut per frame, never by drawing fewer frames. The idle background is free; the scene around a running Visualizer costs 0.7-1.0 ms a frame. Task
Manager reads utilisation at the current clock (light modes run at 400-800 MHz, so Spectrum's 0.26 ms shows 9-20 %):
judge by GPU ms and clock together. Gates for every box: an exact optimisation passes its touched layers' stored
digests and the reactivity store compare unchanged; a lossy one (render scale, fewer samples) is shown to the operator
with stills before it lands. Each box records GPU ms, GPU %, clock and fps before and after on D1, under whatever load
runs. The remaining operator sequence puts the Windows packaging closure first, then step 7 Settings persistence; the remaining boxes then follow reward:
- [ ] 8.0 The broad per-frame fault, first (operator, 29 Nov: "There is a broad architectural performance fault. Even
  Devcurve uses 30% GPU when it would use under 10% before"). Reproduced by the lead: Devcurve expanded at 4K on
  Vulkan, D1 fullscreen, 40 s (`display/d1_run/20261129_gpu_attr_devcurve_fullscreen`): the saver's process 20-35 %
  (median ~26 %), dwm.exe 0.2-1.3 % (not composited), the GPU at ~750 MHz and 50-57 W against 36 W idle. About
  2.9 ms busy a frame at that clock, of which Devcurve's own passes are ~1.4 ms: half is outside the mode, and the
  mode's half is itself far too much for a curve. Find and rank what every frame pays outside the mode's passes (the
  native surface and its composite, the Quick scene's whole-window render, card materials, widgets, the background
  presenter, the swapchain format, extra copies or resolves) and fix it at its owner.
  - [ ] Round 2 residuals (8.6 folded in, same mechanism; exact lobe sharing and opaque-cover rejection are landed): (a) attribute the time outside the timed command buffer
    (present path, waits, other passes: ETW/GPU trace with Windows' own tools); (b) every full-screen 4K layer that
    is static or hidden between Visualizer frames: skip what the mode's output covers opaquely (exact), fold static
    layers, drop clears a pass fully overwrites (exact); (c) the mode straight into Qt's render pass instead of
    through the 4K RGBA8 surface (a rounding change that removes an 8-bit quantisation, the Vulkan uplift rule:
    stills and a diff map to the operator at merge); (d) any further provably exact Devcurve per-pixel cut after the landed shared-lobe sampling;
    a 2x2 lobe skip is lossy and waits for 8.9. No mode is "too complex" for a 4090:
    every figure is our code's.
  - [~] Composite zero-texel discard is built and merged with step 6; Awaiting Validation: native_stream_player
    identity and a live A/B when the operator admits that run. No new build is needed for this candidate.
  - [ ] Lever (c), the mode straight into Qt's pass: evaluate against `composite.h`'s reasons; step 6 is merged.
    Dimming folded into the background draw: rejected (1 LSB on Vulkan at 12 of 16 values).
  - [ ] Native core / Vulkan audit: follow its latest operator-session I5 and displays-on H findings; use nvidia-smi
    for cross-API comparisons. The earlier PDH-derived Vulkan/OpenGL overhead is disproved. Remaining GPU and
    first-frame work is routed in Resume here and 8.4; no repeat of the rejected resolve-change experiment.
- [ ] 8.19 Decay wobble/judder on falling bubbles, Bubble and Extruded Bubble (operator, 30 Nov: "a little bit of wobble
  as a bubble decays which breaks the feeling of smoothness"; the earlier ease + aim attempt was reverted, "you ruined EB
  reactivity"). **Later work: after the Transactional Live Settings work (section 1's Order step 10), before Melt
  Pool (step 12).** Any change needs the operator's explicit approval first, shown: lag/latency/reaction measurements
  (rise AND fall onset lag, drawn radius against the unsmoothed path; falls are latency too) and 10 s quality-88 WebPs
  of before and after showing the difference. No fall smoothing that delays a fall.
- [ ] Side defect (30 Nov, found by the 17 A/B agent, pre-existing): `tests/test_artifact_paths_contract.py` fails twice on
  `tools/gpu_present_trace.py` (`--out` bypasses `artifact_paths`; `tempfile.mkdtemp` at line 128 never cleaned up).
- [ ] Side defect (operator, 30 Nov, not urgent): Studio, Extruded Bubble: Drift applies only to big and small bubbles in
  the Studio, not to microbubbles. Root-cause (Studio adapter vs the simulation's microbubble path), compare live.
- [ ] Extruded Bubble near-defocus residual: after the landed lens-budget correction, inspect the fine-gather
  hand-over around 8 px and highlight-sprite coin chains on bright rims; shader work belongs with 8.4, not baseline capture.
- [ ] **Shared Extra Calm quality edge:** carry Spectrum's demonstrated tiny alternating-input latch cycle into the
  separately authorized 8.19 mechanism review. Extra Calm is optional/default-off and the shared implementation is
  unchanged. The port has no identified wiring blocker, but increasing Calm is not guaranteed to reduce every final
  motion metric. Preserve the retained counterexample; do not retune Bubble/EB or solid-bar hysteresis under this item.
**Accepted reactivity references (operator, 1 Dec; not live work):** use the eight protected High/Vulkan L/P
sets and accepted proofing in `Docs/Guides/Fast_Reactivity_Baselines.md`; routine verification selects affected
mode/case/layers (`reactivity_plan --case ... --execute`), intentional reading replacement follows section 11.1.
Sphere remains intentionally unprotected: do not run its response windows, branch admission or replacement
captures; fullscreen/geometry checks remain separate. L/P/T/C remain separate; timing evidence for new affected
changes follows the same guide, without reopening accepted proofing or adding trace-disabled overhead.
- [ ] **8.10 3D Quality architecture + granular user controls** (operator 29 Nov / expanded 4 Dec). The current
  Settings → 3D Quality page is too thin for the native/Vulkan era: keep the existing General → family → mode
  High/Balanced/Performance/KAK inheritance, but split **budget tier** from individually useful rendering-quality
  mechanisms before adding more controls. Binding design and implementation order:
  `Docs/Future_Work/Scene3D_Quality_Architecture.md`.
  - [ ] **8.10a God-struct avoidance first.** Inventory every current `Scene3DDetail` field and
    `scene3d_detail` consumer, then preserve today's effective pictures while introducing one typed
    quality-feature registry/resolver. `scene3d_quality.py` remains the tier/inheritance authority; mode descriptors
    declare only supported quality-feature IDs; shared feature semantics live once in the feature registry. Do not
    add `vrs`, DLSS, reflection/fog/surface knobs, etc. as an ever-growing `Scene3DDetail` dataclass. Do not create
    per-mode Settings builders or persistence islands.
  - [ ] **8.10b Descriptor-driven 3D Quality UI.** Under 3D Visualizers, each active 3D mode gets its existing Detail
    row plus **only** the granular quality controls that mode has actually admitted. Every row shows its effective
    `Now:` state/reason. Unsupported/unrelated modes do not display a meaningless disabled row. These controls are
    presentation quality, never Visualizer preset or Studio-authored values.
  - [ ] **8.10c One Render Method path; Native/MSAA first.** Do not present MSAA, DLSS and FSR as independent
    additive switches. Add one mutually exclusive per-mode Render Method model:
    `Auto / Native / NVIDIA DLSS / AMD FSR`, but expose only methods that the mode/provider has actually admitted.
    The selected method reveals only its subordinate row: Native → `Anti-aliasing: Auto / Off / 2x / 4x MSAA`;
    DLSS → its admitted DLAA/Quality/Balanced/Performance choices; FSR → its admitted Native AA/Quality/Balanced/
    Performance choices. Start with Native only. Inventory fixed versus tier-derived sample requests, compare 2x
    against 4x for the operator, and preserve exact old Auto behaviour before any default change. Switching methods
    preserves the user's last subordinate choice for each method but never makes Native MSAA and temporal
    reconstruction simultaneously effective on the same scene input.
  - [ ] **8.10d VRS becomes user-controllable only after renderer admission under 8.9.** For each mode that earns a
    VRS route, expose `Auto / Off / On`. On means “use this mode's accepted VRS recipe”, **not blanket 2x2**:
    protected lines/dots/particles/silhouettes/specular edges remain 1x1 exactly as the §6 suitability matrix requires.
    Initial Auto policy: High Off; Balanced/Performance/KAK On through the accepted conservative recipe, with a
    mode-specific override only when evidence justifies it. VRS may coexist with Native/DLSS/FSR only after that exact
    combination is admitted for that mode; otherwise the row reports a concise unavailable reason while preserving
    the stored VRS choice. On OpenGL or unsupported Vulkan hardware likewise retain the stored choice and report the
    effective unavailable/off reason; never manufacture an OpenGL VRS twin.
  - [ ] **8.10e Later quality controls use the same registry path only when they matter** (reflection, shadow,
    volumetric/atmosphere, soft-layer resolution, surface quality, later per-mode reconstruction where separately
    admitted). **Frame Generation is not part of this quality architecture** and 3D Transitions do not gain
    DLSS/FSR/reconstruction controls without a newly measured transition-specific problem and operator approval.
    Mesh shaders, subgroup operations, raw Vulkan, descriptor indexing, attachment load/store policy and other
    implementation mechanisms are **not** user controls merely because they exist.
**Accepted Bubble GPU baseline:** the tile pass and the lead's nvidia-smi pairs are landed (30 Nov);
the native Vulkan audit's H7 owns the evidence. No outstanding tile-pass implementation, merge or baseline run.

- [ ] 8.3 Neon Lake's scene run, 6.60 ms (seven passes into one 4x MSAA 4K target with three colour outputs and
  depth): split it, then drop what no pixel needs (unused outputs, samples where no edge needs them, resolve cost).
  With it the 63 fps draw rate (N5.5's box).
  - [ ] Round 2 (fresh Opus Medium successor from the journal): the reflected sky is a function of direction, so
    evaluate it once a frame into a direction-parameterised sky map the glass and water sample (and the sky
    background pass where it matches), instead of per fragment. Neon Lake is one of the last three ports: matching
    within reason is the lead's call (stills at full resolution against before, crops of glass, water, horizon).
    Then the water shine the same way if it shares the sky. Cost per frame only; cadence untouched.
- [ ] 8.4 Extruded Bubble: shells 3.44 ms, near_defocus 1.13, the backdrop's shafts 0.69. The canary (operator, 30
  Nov): at 4K fullscreen on Vulkan it holds the GPU ~86-88 % busy at full clock (2761 MHz, E1's clean takes), before
  any optimisation. After the Windows packaging closure and step 7 Settings pass, ahead of 8.3 round 2 in the remaining GPU queue.
  - [ ] Deep research round 2 first (operator, 30 Nov: "earlier research concluded too easily"): why one 3D mode holds
    a 4090 at ~88 % at 4K. Profile it before theorising (Nsight Graphics / GPU Trace frame capture of the live Vulkan
    saver, per-pass and per-draw cost, occupancy, bandwidth, overdraw), then the literature on its techniques (shell
    extrusion, near-lens defocus, volumetric shafts, MSAA at 4K, transparency) and the known traps behind each, mapped
    to our passes with measured shares, not estimates. Cheap slot (Sonnet) for the literature, the lead or an Opus
    agent for the capture.
  - [ ] Defect (operator, 30 Nov, Vulkan, E1's D1 run): a bubble near the lens should blur and fade out, but when it has
    fused with another only part of the fusion vanishes, leaving half a fused formation cut off. The near-lens fade
    looks per bubble while the fused surface is shared: the fade must follow the fused shape (one factor for the merged
    surface, e.g. blended by the same weights as the fusion). Check OpenGL too; fix with 8.4's agent, with stills.
- [ ] 8.6 Nothing hidden under an opaque expanded card draws (the 0.7-1.0 ms around it).
- [ ] 8.7 Tools the boxes need: reuse the completed resource/player mappings and selected native readiness;
  remaining mode-specific admission is still required before claiming all-nine-mode accepted stream cost
  (`tools/visualizer_replay/native_stream_cost.py`: offscreen per-pass cost on both APIs). The usage log records the
  GPU clock; a per-pass split inside one Vulkan target's run; the card backdrop's GPU time reaches the timer readout.
  - [ ] The exact-optimisation proof on Vulkan (Sonnet a66b012d1d3e18969): `owner_render_parity --native --api vulkan`
    refuses; native before/after pixel hashes on Vulkan offscreen, the OpenGL path's code and storage reused.
- [ ] 8.8 Once a mode's boxes pass: its full reactivity check (the store compare against stored hashes), once.
- [ ] 8.9 Lossy levers last, each with stills for the operator. **First Vulkan-specific candidate: Variable Rate
  Shading (VRS)**, after exact attachment/pass waste is removed and before temporal upscaling or blanket scene
  render-scaling. Follow `Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6 exactly: start with one
  measured smooth expensive pass at 1x1 vs 2x2, query the legal rate for that target's MSAA count, and never blanket
  coarse-shade lines/dots/particles/silhouettes/UI. Image-based VRS is phase two only if the simple per-draw A/B wins.
  The renderer experiment may prove a mode before 8.10's UI work finishes, but **no VRS persistence/Settings row is
  added until 8.10a/b's quality-feature architecture exists**; accepted modes then enter through 8.10d. The same
  research section owns the exact attachment load/store/resolve audit (folded into 8.0/8.3/8.4) and keeps subgroup
  operations consumer-specific until a compute/mesh kernel profiles as a real reduction/scan/compaction bottleneck.
  After VRS: the heavy scenes below full 4K when expanded (N4.f2's reduced-resolution layers), fewer samples, then
  separately admitted temporal upscaling where a mode's content passes its fidelity/latency bar.
- The other step 8 items stay in their boxes: the Vulkan path's CPU cost (Performance), the Studio's screen-sized
  hidden host, the json and per-key settings residuals.

**Resume here**
- [ ] Unrelated test debris: `test_native_mode_content.py:330` scans no card members from `devcurve.py`;
  the unchanged HEAD renderer reproduces it. Repair that source-scanner contract separately from the native warm
  policy; do not change renderer behavior to satisfy the scan.
- [ ] Studio trace isolation: attribute and reconcile the five failures in
  `tests/test_studio_frame_trace_isolation.py:72` before using that test as an offline-preview gate. Their traces
  contain two existing event-79 route-update samples, while the assertion expects an entirely empty live sink.
  The route instrumentation predates the capture-health receipt; do not hide the samples or relax isolation blindly.
- [ ] Resume in the latest order: Windows packaging closure, then step 7 Settings persistence; their checklists above own next actions. Reuse accepted
  reference sets and proof tooling for affected changes only. The lead owns checkpoints and next dispatch.
  Current Codex roster (operator, 30 Nov): at most one Sol 6.1 High for complex work,
  one Terra 6.1 High for critical audits, and one Terra 6.1 Medium for general/mechanical/document work, plus the lead.
  The 4 Dec degraded-agent override additionally permits Sonnet for bounded implementation/audit and Haiku for the
  explicitly mechanical/steward roles above when those agents are available and genuinely useful. The orchestration
  handbook remains unchanged; these explicit session rules override older model assignments.
  Preserve the operator's 30 Nov usage instruction: the GPU work's 90% weekly brake was lifted; checkpoint into
  main and document remaining work at 95% used (latest operator instruction). Recording/replay wall time is separate
  from model allowance; do not stop a useful capture merely because it takes time. Check allowance before each dispatch.
- [ ] After the Windows packaging closure and step 7 Settings pass, use the native Vulkan audit's latest operator-session I5 and displays-on H findings, not superseded
  E rankings: nvidia-smi shows no material cross-API window overhead; PDH under-reports OpenGL. Bubble is landed.
  Remaining: EB visible/hidden attribution and fused near-lens fade (8.4), switch GUI/resource gaps (step 6), then
  Neon Lake's reflected-sky work (8.3 round 2). Retakes requiring real displays retain the existing operator hold.
- [ ] Python-renderer deletion residuals: Mist/Floor `preview_hidden` native support; Bubble P frame 0 against a valid
  replacement store; stale `test_qtquick_runtime_reality` expectation for removed `visualizer_telemetry`.
  The Python renderer deletion is landed; neither its implementation nor recording recovery remains live work.
- [ ] Retire the six retained worktrees after copying any evidence the plan cites into the main checkout's
  `.artifacts/`: `C:/Users/Basjohn/.codex/worktrees/` `dashboard-naming`, `eb-compute-binding-limit` (N5.6 evidence,
  1.5 MB), `eb-optical-reference`, `native-mat3-packing`, `native-viz-timing`, and
  `.claude/worktrees/agent-ac5f7832a73527151` (earlier N5.6 core and drift journal; its scratch is under
  `D:/Temp/Scratch/SRPSS/worktrees/agent-ac5f7832a73527151/`). All are clean, detached and merged into main.
- [ ] Working rules (operator, 21 Nov; handbook 7a and section 3-4, proof guide section 3): critical path only; related
  work to the agent that holds it, unrelated to a fresh one; regression guards only after acceptance; unattended runs
  at once; briefs name the owning checklists, merges check the report bullet by bullet against the cited evidence;
  ABI numbers reserved at dispatch; main built once per batch of C++ merges. Turned cards (operator, 28 Nov): rotation
  is a minor side feature; turned cards get a visual look for gross defects (placement, rotation, missing content,
  broken geometry), not parity scrutiny.
- [ ] Waveform follow-ups:
  - [ ] Watch: one GL_INVALID_ENUM on the route's first 4x frame on OpenGL (none single-sampled; a debug context caught no
    message); not the Group Wave squares (numeric overflow, fixed). Attribute with the next OpenGL route work.
  - [ ] Watch: the quiet-GPU `stream_ring` recheck (`mesh_buffer_check.py --rounds stream_ring`, GPU state before and
    after, margins against 0.05 ms) with Waveform now drawing natively.
  - [ ] N5.4's deferred Display 1 timing proof (Layer T, `7b0663cf5`). The 23 Nov comparison measured 50.0 / 77.2 / 51.4
    draws per second across Vulkan/OpenGL/Vulkan with the same settings and recording. Vulkan began about 51 Qt cycles
    per second from about 90 GUI requests. Trace delivery of `QEvent.UpdateRequest` to the same `QQuickWindow` beside
    the native item's request, swap and next Qt frame-begin. Use the split to attribute the wait before any scheduling
    change. The port order and the post-port optimization sequence govern this follow-up. Evidence is indexed in
    `Docs/Reference/Benchmarks.md`.
    - Step 4 (29 Nov, Display 1, no load, `anything_mixed2`): Waveform draws 52.6 a second on Vulkan (swap gap 19.8 ms
      median, 6.3 % late) against 83.6 on OpenGL (11.46 ms), both from 90 revisions a second. Sphere on the same
      Vulkan loop draws 89.8 (4803 draws of 4805 publishes, 11.13 ms), so the wait is Waveform's route, not Vulkan's
      frame driver. Evidence `visualizers/{waveform_ribbon,sphere}/step4_d1/20261129_t_*`.
- [ ] Background track: N5.2f's box keeps the D1 hitch rows (section 1 Order step 4) and the non-indirect fallback form.
- [ ] Transition warm-up side defects (N5.2h fix 7):
  - [ ] OpenGL is loaded at saver start (2547 OpenGL constant objects at reveal) by an owner that is not a transition.
    Find the importer; drop it if the product does not need PyOpenGL there.
  - [ ] Capillary Bloom builds 2 shader texts at run start (`native_fields` / `propagation_recipe`; kept out of the
    strict warm-unit test); run starts are ~11 ms for Membrane and Page Curl, ~9 ms for Crumble.
  - [ ] Decide on the record-only Python GL code still kept in `fullscreen_pass_check.py:504` and
    `transition_route_check.py:462/529/1314` (keep as record, or delete).
  - [ ] The GL warmer's audit lows, if its fix round left any: unbounded stop wait, no device-loss stop, exit without
    `aboutToQuit`, stop thread unchecked.
  - [ ] Watch: 16 startup GL program-cache entries match no core program (likely Qt Quick's own).
  - [ ] Burn's shipped media strip predates the current Burn transition: regenerate it with
    `tools/native_transition_capture.py`.
- [ ] Performance (every port has landed; now section 1's step 8). Inside a run,
  the saver's CPU on native Vulkan transitions is 28-36 % of a core (Beam 32.9 %, the four 3D scenes 28-36 %, Jigsaw
  highest; Jigsaw's GUI tick also about 1.25 ms against 0.5, its piece table packed every frame), while GPU render time
  halves against Python OpenGL. The first step is the same inside-run figure for Python OpenGL, so the ratio is like
  for like (the earlier whole-row figures included idle time between runs). Not one transition's own: it is the Vulkan
  path. Root cause (the present path, the frame driver, the trace and sampler on that path) at its owner, through
  the scripts (step 8); evidence
  `tools/baselines/preflip/beam_*` and `crossfade_native_vulkan*`.
- [~] `--perf` overlay on Vulkan (operator, 21 Nov): the Visualizer's overlay showed no fps, rev or age when the saver
  ran on Vulkan (`--vulkan`). Step 4 (29 Nov): the live check reads the HUD text on Vulkan for Waveform and Sphere
  (`perf_hud_text`, HUD age 13.3 ms median; `[PERF_HUD]` lines in `screensaver_perf.log`). Left: the operator's look
  at the overlay on Vulkan.
- [ ] The Oscilloscope: its two side defects and its backlog line (N5.1 Oscilloscope box).

**Open work by slot**

The latest sequence above owns dispatch: Windows packaging closure → step 7 Settings persistence.
Use the operator's Codex roster in Resume here;
the lead audits every slice, with Terra 6.1 High only where critical risk justifies an independent audit.

### Item 0. Operator defects of 11 Nov: section 1B (backlog; its own internal order; see section 1's Order)

### Item 1. Operator-reported defects first

- [ ] Foundry UX (operator, 14 Nov): `Docs/Future_Work/Foundry_UX_Audit_2026-11-14.md`; open from it, for the operator's
  pick: its remaining high and medium findings and the Build Foundry's port from Tkinter to PySide6.
- [~] Defect (operator, 14 Nov): a Studio window's taskbar icon in frozen builds is Windows' default box. The static
  cause is unproven (likely an icon Qt could not decode). Lead: check the next GitHub frozen build's `[ICON]` startup
  line, any no-icon warning for a shown Studio window, and the taskbar.
- [ ] Lean guard output (unit tests only so far). Lead: confirm on the first real run of each:
  `native_stream_player.py` leaves only `work/index_<api>.json`, the report and `failing_frames/` in the evidence (no
  `frames_*.bin`), `owner_render_parity.py --native-only` completes with `_LastFrame`, and
  `bubble_display_wide_response.py` / `extruded_bubble_music_response.py` publish through `evidence_media`. The judged
  `--native` run still spills the whole take to owner scratch until it exits (transient).
- [ ] Bubble's fast-proof baseline and record check (found by the C guard, 22 Nov):
  - [ ] The accepted `native_render_parity.json` used by `--accepted` predates the card quad (ABI 31/32), so no frame
    keeps its verdict and every guard judges all frames; take a fresh accepted Bubble baseline on main, with
    input 22's tracked exception, and point the guide's Bubble guard command at it.
- [ ] Defect (operator): in the Dashboard profile, clicking a link kills the cursor halo completely. Root-cause and fix at
  the halo's owner, with a test.
- [ ] Material density, composed-stack readability and Studio surfaces: section 1A, item 1.7 (with 1.7a, 1.7b).
- [ ] Native Settings corners: section 1A, item 1.9. Keep their acceptance and reversible checkpoints separate.
- [ ] Circle selector for direction controls (operator, 22 Nov; much later, with the Studio work): Bubble's gradient
  direction and the other direction controls use the circular visual control, `DirectionMapper` /
  `DirectionChoiceMapper` in `ui/widgets/visual_controls.py` (NOT Bubble's old gradient control, which it replaces),
  adapted for Qt Quick where the Studios need it. It allows custom positions, and where the
  element makes sense a two-node "pie" range: e.g. specular with two pie points creates speculars anywhere between
  them. Defaults stay exactly as now (presets untouched); Settings spec system owns the values.
- [ ] Studio stall, clip selection and sidecar log (contract: `Docs/Reference/Visualizer_Studio.md`; the control-hints
  test runs on a never-shown window), D1 run (1B.14 harness) with the lead's checks:
  - [ ] Edit Reaction Mode while Waveform plays (the Studio keeps responding; the sidecar log shows the replay).
  - [ ] Pick Human once (the clip selection lands once, with its sidecar log line).

### Item 2. §7.1 Waveform Ribbon reactivity (operator, 7 Nov night: "Adaptivity is the enemy")

Contract: `Docs/Guides/Visualizer_Reactivity_Authoring.md` (§2B, §2C, §13D). Evidence:
`.artifacts/evidence/visualizers/waveform_ribbon/memoryless_reactivity/` (`20261107_lead/`, `20261107_bands/`) and
`.artifacts/webp/visualizers/waveform_ribbon/memoryless_reactivity/`.

- [~] Lead review on a rendered showcase WebP on recorded music: Frozen Past (Preset 5), live.
- [~] Lead review on rendered Studio frames (D1 run, 1B.14 harness): Pulse Count, Pulse Falloff and Freeze Deflate in
  the Studio.
- [ ] Vocals first, remainder: a kick inside sustained bass raises the swell 21% less (median .058 -> .046; those
  kicks also reach Kick Accent now); check it on the operator's look before tuning Pulse Strength's mid-led routing
  further.
- [ ] Breathing as a swell and release with proper motion (operator: 2D Bubble's breathing is the reference; guide
  §13A). Breathing is now only a faster release in soft passages.
- [ ] The onset reward is still sized by the bus's adaptive flux threshold (about 1 s of context: the same kick right
  after a dense passage scores .22 against .61); size it on the fixed scale.
- [ ] Group Wave's separation from Travelling Pulse and the pulse bands' colour edges: their boxes are in section
  7.1, "Reaction: travelling energy pulse".

### Item 3. Expanded Visualizer M2 onward (plan 01; operator's M1 amendment: a mode switch never re-expands)

Contract and phase ladder: `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md`
(§0.6 capable modes, cycling and inset; §G overlays; M3c Fullscreen Edit). Next: M2b, then M3 and M3b/M3c follow-ups.

- [ ] M2b, Spectrum's width-scaled bar count (operator, 8 Nov: "20% more if fullscreen and horizontal"): the display
  rule is built (`widgets/spotify_visualizer/spectrum_display_bar_count.py`, round(1.2 x) bars, cap 64, resampled
  by the renderer); the width-ratio DSP recompute of plan 01 M2b stays open and needs the hidden activation
  transaction (an engine bar-count change bumps its generation). Spectrum's own edge fade is part of it.
- [ ] Expanded Visualizer on D1 (1B.14 harness), lead review of grabbed frames: the expanded card's inset (operator,
  7 Nov night: "Don't reach nearly close enough to the screen borders") and the ordinary widgets and their shadows
  fading out with it (operator: "Don't really hide/disable the widgets underneath"; 14 logical px at 2560 x 1440
  was 30). Complex transitions under the takeover are M4.
- [ ] Bright-area text switch (operator's long-term item, plan 01 §G): overlay text white with a soft shadow should
  sampling the already-rendered frame, or a tiny luminance probe only while an overlay shows). Not built.
- [ ] Now Playing on D1 (1B.14 harness), drag and hover driven by messages, lead review of the frame trace and
  grabbed frames: Show On Hover (`now_playing.hover_reveal`) and Now Playing's parts as the block's children in
  Fullscreen Edit (`now_playing.child_geometry`): the child lock, a part drag and the hover re-fade on the real
  display.
- [ ] Side defect (8 Nov): `tests/test_qtquick_system_audio_osd.py::test_osd_colour_inheritance_respects_active_widget_
  theme_and_authored_overrides` fails when run after `tests/test_visualizers_fullscreen_mode_pill.py` in one
  process (passes alone; reproduced on the base): Widget Theme state leaks between the files.
- [ ] M4 (plan 01 `02_E0_Covered_Display_Admission.md`): the GPU/render-thread measurement with photo changes on the
  other display.
- [ ] M4: the two-monitor look, as a D1 run (1B.14 harness, Expanded Visualizer on D1 with a hidden D0-side owner);
  what truly needs both displays visible is listed in that report, not assumed.

**Next (admitted, in this order):**

### Item 4. Settings round-trip native residual

- [ ] About 2.5-6 MB of native heap per open/close, and the Studio's about 1-2 MB per session (measurements and the
  next step: section 3, "Settings round-trip memory growth").

### Item 5. Card/theme legibility beyond item 1.7 (details at section 4)

- [ ] Rerun `tools/theme_legibility.py` against final composed surfaces.
- [ ] Re-author the raw linked Widget Theme roles that fail `tools/theme_legibility.py`, especially widget.accent on
  widget.panel and header surfaces, and keep the concrete failing roles listed in its report; runtime ink correction
  does not make a raw mirror export pass.
- [ ] Fix light-theme widget shadows, then inspect actual faint text over the resulting cards (analytic panel
  contrast alone does not account for the shadow's effect); 4x crops, lead review.

### Item 6. Hygiene

- [ ] **Settings persistence in proportion to the change (operator, 29 Nov; after N5.8, the Studio's migration;
  4 Dec: immediately after the Windows packaging closure).** Every
  write re-serialises the whole `settings_v2.json` (795 KB, a 711-key Visualizer section): the writer's `json.dumps`
  holds the GIL about 6 ms per write and grows with the file. The store is one encapsulated owner
  (`core/settings/json_store.py`: keys to values, one writer thread). Keep that authority and its ordered writer;
  establish the manager/store change-set boundary before splitting persistence by owner and rewriting only the
  part that changed. The Visualizer gets its own file (operator, 29 Nov): its section lives under the `widgets` root, so a
  per-root split alone would not isolate it, and its section and Custom cache are written together, so one file keeps that
  write atomic. Per-mode files only if the measurement asks for them. Carry: the one-file migration both ways, atomicity of a
  write that spans roots, backups and restore, and the readers of the file itself (`storage_paths.py`,
  `tools/visualizer_live_check.py`, `tools/settings_window_probe.py`, 16 tests). Measure before and after on a
  real-sized copy.
  - [ ] Start with the source inventory and scoped Studio-prerequisite reconciliation, then follow the ordered
    design/proof slices in [the storage change boundary](Docs/Architecture/Settings_Bucket_Persistence_Contract.md#storage-change-boundary).
    `set_many` is not currently a single transaction; splitting files alone does not provide a recoverable
    cross-owner commit. Keep one manager/store/writer authority and preserve the active Studio editing contract.
    - Slice 1 landed 4 Dec (agent `afe5d7870e1722c3b`): the owner inventory and baseline are in
      `.artifacts/evidence/settings/write_baseline/20261204_slice1_baseline/` (`owner_inventory.md`, `baseline.json`);
      `tools/settings_write_baseline.py` reruns the same cases after slice 4. Lead's rulings from it:
      the Studio prerequisite holds nothing (no N5.8 residual touches settings storage, the Studio value cache or the
      active-path projection); the Custom cache is its own top-level root `visualizer_custom_presets`, not part of
      `widgets`, so the Visualizer file carries two roots' worth (the section and that root); `storage_paths.py` is
      not a reader of the file (the path owner is `determine_storage_path` in `core/settings/json_store.py`).
    - Slice 2 landed 4 Dec (same agent): the storage design is the contract's "Storage design" section
      (partition, S/C crash tables, load table, migration, the ten questions, test table). Lead's rulings, which
      override the draft where they differ:
      - Unchanged means `same_stored_value` (strict, type-preserving) at every gate, the store's included: one rule,
        the one the Visualizer helpers already use. Slice 3 proves a real-dialog open and save without edits moves
        no revision, which is where a 50 / 50.0 emitter would show.
      - No cross-process lock; the stale-view residual is accepted. Finishing a foreign redo record (C0) comes before
        every commit, single-owner ones included, or a single-owner replace could strand half of a pair.
      - The split layout gets new file names (`settings_v3.json`, `settings_v3.visualizer.json`,
        `settings_v3.commit.json`); migration never modifies or deletes `settings_v2.json`, which stays as the
        pre-split copy (the draft's M0 backup and its downgrade orphan rule go). Once `settings_v3.json` exists the
        v2 file is ignored. An older build then keeps a complete, older profile instead of silently defaulting the
        Visualizer and orphaning the newer edits (this machine runs an installed older build beside the source).
        The reverse tool writes `settings_v2.json` from the store and removes the v3 set. The installers' reset
        deletes the v3 set as well (slice 4; proven at the next build the operator calls).
    - Slice 3 landed 5 Dec (implementer `aff2b10e28d82a259`, independent Sonnet audit `a788fbc045c9c4a3f`, merged
      with the audit's fixes): `core/settings/change_set.py` (`owner_of(key)`, `ChangeSet` with `keys` and `owners`),
      `JsonSettingsStore.change_set()` / `last_change_set` / `change_marker()`, the strict unchanged gate at
      `setValue`, compare-before-bump for `update_metadata` and `replace_all`, `SettingsManager.change_set()` deferring
      notices to the commit, `set_many` and the Visualizers tab save as one set. 22 tests in
      `tests/test_settings_change_set.py`; the audit made three unfailable tests able to fail, added the display
      section case and found that `load()` inside an open set silently discarded the set's applied write, now refused
      with `SettingsDurabilityError` and a test. 80 test files swept: nothing fails only on the branch. Cost: about
      1 ms more per `set_many` call, other timings within noise (baselines in
      `.artifacts/evidence/settings/write_baseline/20261205_slice3_audit/`).
    - [ ] Slice 3 side defects (found by the audit, none blocking; each goes with the slice that touches its owner):
      `ui/studio/settings_link.py:194` `_draft_config` writes the Custom cache outside a change set (slice 4b);
      the store lock is held for the whole body of the Visualizers tab save (measure before changing; L0-L7 reworks
      that save); a peer manager on the same store gets its notice from the committing manager's set, not its own
      (stated in the contract by 4b); the `sync()` early return has no test (4a adds it with the dirty owner set).
    - [x] Slice 4a, owner files and the commit (landed 5 Dec, merge `05fe8ab57`; agent `a175b9d7aa47e522d`, core-critical: one fresh Sonnet 5.5 agent at High; the lead's rulings
      and the contract's sections 1 to 4 and 9 are fixed inputs, not open questions). In order, one commit each:
      (1) pure functions with unit tests: split a snapshot into the `main` and `visualizer` payloads by `owner_of`
      and join them back, the record's shape and digests, the per-owner replay rule; (2) the store's `_dirty` flag
      becomes a dirty owner set and the writer does S1-S3 and C0-C6, coalescing by union; (3) load of the
      `settings_v3` set with record replay and the load table's v3 rows, and forward migration as ruled (a profile
      with only `settings_v2.json` loads it, marks both owners dirty and the first flush writes the v3 set as one
      cross-owner commit; the v2 file is never modified or deleted, no M0 backup, no orphan rule for v2); (4) the
      fault tests of the contract's table: cross-owner and single-owner crash at every step, failed flush visible,
      coalescing, foreign record, untouched bytes, migration interrupted before and after C3, owner corrupt,
      profile isolation, R1.
      - Dispatch gate (lead, 5 Dec): runs are the focused settings and persistence test files (minutes) and
        `tools/settings_write_baseline.py --reps 3`; no saver run, no build. Later use: the fault tests are the
        standing guard for every later change to the writer. Cannot judge: two real processes on one profile (the
        accepted residual), an installed older build, real power loss. Everyday check: the untouched-bytes and
        all-old-or-all-new tests. Debt guard: one writer thread, one revision source, no lock file, no timer or
        poll, no second serialiser, nothing reads the record by key. Pre-mortem: a "crash" simulated by skipping
        code instead of raising at the real replace seam proves nothing, so every crash test raises inside
        `_atomic_replace_durable` or the temp write and reloads with a fresh store; and the agent runs out of
        context mid-protocol, so it commits per stage and stops to report at about 150k.
      - State 5 Dec: all four stages committed on `worktree-agent-a175b9d7aa47e522d` (`2012a18c2`, `6fff49667`,
        `7fe157840`, `cf449da29`), not merged. New `core/settings/owner_files.py`; 77 new tests in four files;
        sixteen mutations run and caught by the implementer; baseline: a Visualizer write serialises 171 KB
        instead of 824 KB, a single key 654 KB, one file touched each. Its own additions to the design, to be
        judged: orphan/corrupt moves queued at load and done by the writer; an own leftover record removed after
        a single-owner commit; a foreign record recognised by pid. Independent audit before merge: agent
        `a52b8961abac70810` (Sonnet 5.5 Medium), with the lead's hazards a to g (own leftover record with a
        single-owner commit, pid as identity, under-write from structural sharing, queued moves, in-place
        migration, unreadable or conflicting v2, second writer). After merge a source run migrates the real
        profile to the v3 set (v2 untouched), so 4b follows at once: `tools/visualizer_live_check.py` and
        `tools/settings_window_probe.py` still read `settings_v2.json`.
        Audit result (5 Dec): hazards a to g hold, each with a test (`tests/test_settings_owner_audit.py`, 36
        cases). Two real defects found and fixed on the branch: a refused `main` was moved away before its
        replacement was durable, so a crash in between orphaned the intact Visualizer file (now copied to
        `backups/` and left in place); a quarantine move that failed blocked every later save (now best-effort,
        logged). Two direct-reader tests repaired. 237 settings tests pass on main. Baselines:
        `.artifacts/evidence/settings/write_baseline/20261205_slice4a` and `20261205_slice4a_audit`. Low, for
        4b: the one-file load ignores the v2 file's `profile` field (a v2 file of another profile would be
        adopted). Not verified by anyone: two real processes on one profile, real power loss, an installed
        older build.
    - [x] Slice 4b, the callers (agent `ae0ff732f8e9d0f44`, Sonnet 5.5 Medium, landed 5 Dec): `tools/settings_reverse_split.py` (writes
      `settings_v2.json` through the retained one-file serialiser, then removes the v3 set); the installers' reset
      lines delete the v3 set (proven at the next build the operator calls); `backup_settings` deleted;
      `_write_migration_backup` through the shared atomic helper; `_ensure_widgets_defaults` normalises;
      `_draft_config` inside a change set; the three real-profile tools on a copied or temporary base; the direct
      readers and the tests that name the profile file; invariants I1 to I5 each proven through the public calls;
      the contract's superseded rows rewritten to the landed design; the one-file load checks the v2 file's
      `profile` field (audit, low).
      Landed with the lead's review fixes (the reverse tool exits 1 on a refusal; the 4a audit's note test now
      asserts the refusal). New `tools/profile_copy.py` (tools read a scratch copy through a real manager). The
      Dashboard profile's earlier name `Screensaver_MC` is accepted by the profile check (the real Dashboard file
      carries it). Lead's rulings: `_ensure_widgets_defaults` keeps storing as it does (normalising there breaks
      the test that pins no migration during the default merge, and that test is the contract);
      `_write_migration_backup` stays on the manager's thread at init (a writer-thread route would be a second
      writer path). Not verified: the installers until the next build; the probe's `--launch` path; I1 to I5 have
      tests in `tests/test_settings_change_set.py` but no negative controls, and whether I2 drives
      `apply_layout_slot` itself is unchecked (both go to the slice 4 audit).
    - [x] Slice 4 audit, merged 5 Dec (`404863fcf` plus the lead's R1 fix). 40 mutations, each reverted. Fixed with
      a test: an unreadable redo record that could not be moved to `backups/` refused every later save (now set
      aside best-effort); the Visualizer schema migration took two revisions, not the one the contract claimed
      (now one change set). Nine mutations no test caught are covered (fsync, the Windows and POSIX durability
      steps, two profile checks, I1, I2 through the real layout-slot path, I3). Rulings on what it reported: R1
      fixed by the lead (another profile's older-format main at the v3 path refuses main only; this profile's
      Visualizer file is read, never set aside; contract load table row added); R2 accepted (another profile's v2
      file in this folder is left untouched, the profile starts at defaults, error logged); R3 accepted (C6 record
      removal is best-effort); R4 accepted, low (`tools/profile_copy.py` leaves out the redo record). 285 focused
      settings tests pass on main. Not checked: real OS durability (fakes only), two real processes, the
      installers (the next full build). **How the Opus 5.5 Medium audit behaved:** nothing invented, a
      reproduction for every finding, it changed nothing that touched a ruling and stopped inside its context
      budget; it found two real defects a Sonnet build and a Sonnet audit had left. Was:
      Slice 4 audit (agent `aa77369ccbd6593f4`, dispatched 5 Dec after the 4b merge; fresh Opus 5.5 Medium, independent of both; operator, 5 Dec: "use Opus Medium for audits
      on strong targets going forward, this will also show us its behaviour and reliability", so the lead records
      here how the audit behaved: what it found, anything wrong or invented): the audit bar's receipts checked against the
      diff, with a mutation per crash-table row (remove C0, swap C3 and C4, skip the fsync, drop an owner from the
      union) that a test must catch.
    - [ ] **Operator's direction for the Settings work (5 Dec, verbatim):** "Make sure settings is still moving in
      the overall correct direction where we achieve safe live settings for eventual SMP, minimize teardowns to
      when strictly needed (visualizer can pause or fade out and fade in), fix pointless writes of huge unrelated
      sections and of course the root, the camera position saving stall in 3D modes without losing that
      functionality." Mapping: live settings and teardown are L0-L7 below (its least-disruption hierarchy already
      names park and fade); the two write items are slices 5 and 6 here. Same day: "Make the best long term
      architectural decisions for settings, it seems like you are already thinking in good directions." So the
      lead rules the settings architecture for the long term (L0-L7 and SMP in view), not the cheapest patch.
    - [x] Slice 5, writes in proportion (landed and audited 5 Dec; after the slice 4 audit): after 4a a single key still serialises the
      whole 654 KB `main` file and callers still store whole roots (`set("widgets", ...)`, the Visualizer section
      as one value). First an inventory with measurements (read-only): every caller that stores a root or a whole
      section for a one-field change, what each write serialises, and which sections make `main` large. Then the
      lead rules between narrower keys at the callers and a further owner file, by the numbers.
      Inventory, 5 Dec (agent `a58ddfe2f0c588774`, real profile copy; the 654 KB / 171 KB figures above were the
      padded synthetic baseline): on the real profile `main` is 113 KB (0.7 ms) and the Visualizer file is 648 KB
      (about 6 ms per write, every mode switch, preset change, tab save and Studio commit). 536 KB of that is one
      value stored twice, byte-equal: the Shockwave Grid terrain heightmap (`shockwave_grid_terrain`, 268 KB) in
      the section and again in the Custom cache. Whole-root callers are not the cost: the change set already
      names exact children, the strict gate stops unchanged repeats (0 revisions), and no widgets-root write
      dirtied the Visualizer owner. No write at startup, Settings open, or open and close untouched. The one
      recurring write without a real change: switching Settings tabs sets `ui.last_tab_key` and
      `ui.last_tab_index` as separate calls outside a change set (`ui/settings_dialog.py:1690`, 10 switches made
      16 revisions and about 1 MB of writes). Not measured: Studio open and close, saver start and exit, how often
      Studio commits fire, whether a Studio edit also rewrites the Custom cache.
      Lead's ruling: narrower caller keys buy nothing and splitting `main` is not worth it. The work is (1) the
      terrain leaves the ordinary Visualizer write (its own owner file, written only when the terrain changed,
      stored once when the section's and the cache's copies are equal), designed after the camera diagnosis so
      both land on one writer change; (2) the tab-switch writes become one change set. The design goes through
      the contract first, as slice 2 did.
      Full build, 5 Dec 02:12Z: both products built on GitHub from `4a3d28cab` (5.1.5), receipts in
      `build_evidenceuild_runner_{dashboard,screensaver}_20261205_033020_721837.log`. Not run yet (displays
      off). It does not prove the installers' v3 reset lines: no installer is compiled on GitHub.
      Second full build, 5 Dec 05:1xZ, after slice 5 and the camera commit regression fix: both products built
      on GitHub from `ad0ab9859` (5.1.5), receipts `build_evidenceuild_runner_{dashboard,screensaver}_20261205_063034_254621.log`
      (the first build's receipts were cleared by it). This is the build to run when displays are back; not run.
      Displays back 5 Dec; the lead's real-window checks, run from source on D1 (the frozen build itself is
      still not run):
      - Terrain file, on a copy of the real profile: the first save from `settings_v2.json` (795,590 B) wrote
        `settings_v3.json` 113,061 B, the Visualizer file 112,471 B and the terrain file 536,078 B holding exactly
        the two carved leaves; open 1.7 s, flush 146 ms.
      - Paused Voxel Sphere Studio: `live` 2,187 ms after the open with the transport not playing, 5 re-offers, no
        seek.
      - Studio density 0.70: panels read as material over the Glass theme; stands.
      - Camera save (operator: "real time play, camera moves, opens in studio and is the new position without
        extra stall in the camera move"): Dashboard live run of Extruded Bubble with the recorded clip, two
        held-left drags on the card (`d1_run` step `drag`, new); `[VIS_ORBIT] Saved` at each release, turn 0.054
        to 0.631, tilt 0.13 to 0.474; publications a steady 90 a second through both drags, publish to GUI wake
        at most 10.9 ms (p99 5.3 ms). Settings then the Studio opened on that saved profile: the Studio's view is
        turn 0.6315, tilt 0.4744, the stored values. Evidence
        `.artifacts/evidence/display/d1_run/20261205_camera_move_live/`. Two processes; one process from the
        running saver to Settings to the Studio is the L1 harness.
      - Studio orbit release through the bridge: Neon Lake `endOrbit` 55.7 ms (curated preset, no file write),
        Extruded Bubble 32.5 ms writing only the Visualizer file; Studio close 48 ms.
      - [ ] Side defect: GUI gaps of 92 to 191 ms during Neon Lake orbit moves in the Studio (not at release);
        unexplained, measure with L0's tools.
      - [ ] Side observations to class: "Failed to create a precise timer with interval 20 ms" 36 times in a
        Settings run; "QWindow-based QOffscreenSurface outside the gui thread" at a Studio mode switch;
        "QRhiGles2: Failed to make context current" at Studio close; `[FEEDS][DISCOVERY]` fetches in a
        `--noupdates` Settings run.
      - The frozen second build on D1, 5 Dec, from a scratch copy of the real profile (the process given that
        copy as its roaming folder): Dashboard 30 s, exit 0; Screensaver `/s` 30 s, exit 0, on D1 only;
        Diagnostic screensaver 40 s, exit 0, first wallpaper 5 s after start, reveal complete at 8 s, no error
        or Qt message in its log. Each wrote the three v3 files beside the untouched `settings_v2.json`
        (Screensaver 113,058 / 112,471 / 536,078 B). Not covered: the installers, the Studio and the updater in
        the frozen build, a long run.
        Lead's mistake: Git Bash turned the `/s` argument into `S:/`, so four launches opened the frozen
        Settings dialog on display 0 instead of the saver on D1 (scratch profile; nothing of the operator's
        written). A product launched from Bash with a slash switch runs with `MSYS_NO_PATHCONV=1`.
      - [x] Side defects, operator's screenshot from the Dashboard on D1, 5 Dec ("text comes out of the left
        widget and the borders cut instead of wrapping in the second"): the Friend Pulse card's Unavailable
        state lets its last line ("Connect Steam in Settings to see the friend roster.") run over the card's
        bottom border; the Anime News card cuts its two story tiles off at the bottom (their lower border is
        gone) where the tiles should fit the card. One Sonnet agent, worktree. Agent `a5713610433e217be`, dispatched 5 Dec.
        Merged 5 Dec (lead reviewed the 1.5x captures; 90 tests pass on main): Friend Pulse's quiet states are
        laid out inside the card body; a shortened Feed Grid tile keeps its border, the image gives up height
        first, then the title goes to one line, then summary and meta are left out whole (a second defect found
        on the way: the title painted over the meta line). Evidence
        `.artifacts/evidence/widgets/card_overflow/20261205_fit/`.
      Next: L1 (agent running), then L1's audit. Settings look round 2 is merged.
      Design ruled by the lead, 5 Dec (replaces "stored once" above; build agent `a1b825e91d7c489ae`, Sonnet 5.5
      Medium, worktree, dispatched 5 Dec 02:25Z):
      - A third owner, `terrain`, file `settings_v3.terrain.json`, same envelope as the Visualizer file (it names
        its owner). `LAYOUT_VERSION` stays 3: a bump would make every v3 `main` read as a one-file profile and
        set its Visualizer file aside.
      - What it owns is one table of exact leaf paths (carved leaves), in the module that owns `owner_of`: the
        Shockwave Grid terrain heightmap in the Visualizer section and the same leaf in that mode's Custom cache
        entry. Nothing else moves. Another large leaf later is one more row, not a new mechanism.
      - `split_snapshot` lifts the carved leaves out of the Visualizer payload; `join_snapshot` puts them back.
        The store's image, every reader and every notice key are unchanged: this is storage only.
      - Dirty rule: `terrain` is owed a write only when a carved leaf's stored value changed
        (`same_stored_value`), whatever key the caller named (the Custom cache is written as a whole root). A
        Visualizer write that leaves the carved leaves alone never touches the terrain file, and the reverse.
      - No reference or de-duplication encoding: the two copies are stored as two leaves. Reason: a reference
        form is a second storage shape to keep correct for ever, to save 268 KB on a write that happens only
        when the terrain is sculpted, on the writer thread.
      - Commit: the existing record discipline with up to three owners, order `main`, `visualizer`, `terrain`;
        one owner changed is the single-owner path. C0 before every commit, as now.
      - Load: terrain file missing = those leaves absent (defaults apply, as any absent leaf). Unparseable,
        wrong owner or wrong profile = that owner refused and at defaults, file queued for `backups/`. A terrain
        file beside no readable v3 `main` is an orphan like the Visualizer file. A v3 Visualizer file that still
        holds carved leaves (every profile written before this slice) is read as is and `visualizer` plus
        `terrain` are owed, so the next flush moves them in one commit; if both files hold a leaf the terrain
        file wins. A one-file profile is owed all three.
      - The reverse tool, the profile copy tool and the installers' reset lines learn the third file.
      - Second part, same slice: the tab-switch writes (`ui/settings_dialog.py:1698`) become one change set.
      - Gate: contract section first (load table, crash table rows for three owners, test table), then code;
        focused settings tests; a measured before and after of one ordinary Visualizer write and one terrain
        write on a profile copy carrying a real-size heightmap. Then an Opus 5.5 Medium audit (storage).
      Built and merged 5 Dec (`6cc09c989`; agent `a1b825e91d7c489ae`, worktree retired). 404 focused settings
      tests pass on main. Measured against the old code (`0fa67a8d2`), a profile with the default heightmap in the
      section and the cache, 30 runs each: an ordinary Visualizer write 9.8-10.0 ms and 282,712 bytes before,
      7.0-7.1 ms and 56,319 bytes after; a terrain write 226,607 bytes, time unchanged within noise. The durable
      flush dominates the time, so the gain is mostly bytes. What the build added beyond the ruling: the dirty
      decision is by value against two stored baselines in the store; when the value check leaves no owner it
      falls back to the owners the caller named; `ChangeSet.owners` is still by key. Not verified: the installer
      lines are not compiled. Audit: Opus 5.5 Medium, agent `af0be2c37bf26af22`, dispatched 5 Dec (mutations per new
      contract row, under-write hunt, the GUI-thread cost of the value check, the consumers of `ChangeSet.owners`).
      Audit result, merged 5 Dec (agent `af0be2c37bf26af22`, worktree retired; 421 focused settings tests pass on
      main). 41 mutations: 15 not caught by the slice's tests, 8 now covered by `tests/test_settings_slice5_audit.py`
      (12 tests), 3 were caught already (the auditor's patterns missed the `.iss` line endings), 4 change no
      behaviour. A random run of edits, failed writes and crashes over 150 seeds found no lost write. Defects:
      D1, fixed: beside a missing or refused Visualizer file the load made a Shockwave Grid Custom entry holding
      only the heightmap (likely to stop the real Custom snapshot being captured; inferred, not run). The cache
      row of the carved-leaf table is now joined only into an entry that exists; otherwise it is left out and
      `terrain` is owed. An entry that holds only the leaf is kept as an empty entry in the Visualizer file, which
      is what lets the join restore it. D2, accepted as a known limit: the terrain file wins when both files hold
      a leaf, so a heightmap sculpted in a pre-slice build after a newer build wrote the terrain file is lost;
      running an older build after a newer one is not a supported path. The contract's false claim (the terrain
      file's leaf "is the later one") is corrected. GUI-thread cost of the value check, median of 200: 5.5 us for
      an ordinary key, 68 us for a Visualizer key, 301 us when one height changed. `ChangeSet.owners` has no
      production reader but the store itself, so the by-key label cannot mislead today; live routing would want
      that label anyway. Not checked: real file-system durability, two processes, compiled installers, Studio
      undo through the UI, the downgrade with a real older build. **How the Opus 5.5 Medium audit behaved
      (second audit):** every defect reproduced, inferences marked as inferred, it corrected its own first-run
      miss on the installer mutations and its own earlier worry about the empty entry, stayed inside its budget,
      and changed nothing that touched a ruling until ruled. Nothing invented that the lead could find.
      Side defect from it: `get("display")` returns canonical defaults, not the stored `display.*` leaves, so a
      caller that round-trips it would change `show_on_monitors` and `render_backend_mode` (no product caller
      seen doing so; check when L0's impact map reaches `display`).
    - [x] Slice 6, the camera save stall in the 3D modes (landed 5 Dec): saving the camera position (Save Camera, Keep View)
      stalls the frame; the function stays. Diagnosis first (root cause with a measured trace: which write, which
      thread, how long, what it serialises), then the fix inside the store's one writer.
      Diagnosis, 5 Dec (agent `a19ba82d467061b38`, real profile copy and a scratch copy of the preset files,
      hidden Studio): the store write is not the stall. Ranked, GUI thread, measured:
      (1) Save Camera on a curated preset, 160 to 600 ms (Shockwave Grid up to 780): `save_changes_to_preset`
      (`visualizer_preset_file.py:332`) ends in `reload_presets(mode)`, which re-reads, normalises and deep-copies
      every preset of the mode (about 600,000 `deepcopy` calls on Shockwave Grid's heightfields), plus a re-check
      through `resolve_preset_payload_settings`.
      (2) Keep View and a Studio orbit release with "Include current camera view", 80 to 130 ms: it runs the
      generic tab save (`_save_settings_now`: deep copy of `widgets`, the 721-key section normalised, Custom
      cache set, whole-root `set_widgets_map`) and publishes a whole-root `widgets` notice.
      (3) With Settings open, each `widgets.*` leaf notice makes three listeners read `get("widgets")`, a 4 ms
      deep copy each (`ui/settings_dialog.py:875` twice, `ui/tabs/themes_tab.py:359`): about 12 ms per notice, 25
      to 36 ms per Save Camera (unit cost measured, call count read from the code).
      (4) The writer's `json.dumps` of the 648 KB Visualizer file holds the GIL 6 to 10 ms per save (slice 5).
      Ruled out: the live card's drag-to-orbit (one 0.8 ms write on release) and per-step Studio writes (none).
      Custom-slot Save Camera is 15 to 25 ms. Not measured: Extruded Spectrum, curated Keep View, other curated
      modes, the real dialog's listeners, the real drive.
      Lead's ruling, all three, the function unchanged: (A) after a preset file save the catalogue replaces that
      one preset's entry from the payload just written; no whole-mode reload and no re-check for a save the
      Studio itself made. (B) a commit whose change is view keys only goes to `write_visualizer_view` (leaf keys,
      leaf notices), not the tab save. (C) the three listeners read the leaves they use, not the `widgets` root.
      C is also L0-L7 groundwork: a listener that copies a root per notice cannot be live. Dispatched after 4b
      merges (`ui/studio/settings_link.py` is in both). Fix agent `a77f2ac57506cb16f` (Sonnet 5.5 Medium,
      worktree, 5 Dec), one commit per part with a test seen failing on the old code, before and after numbers.
      Landed 5 Dec: (A) `vp.replace_preset_from_saved_payload` replaces the one entry and the recorded folder
      state for that file, with the whole-mode reload kept as the fallback when it cannot equal a reload (the one
      pre-write load check stays and its result is reused); (B) `VisualizerSettingsStore._commit_view_only`:
      `write_visualizer_view` in one change set, the Custom cache's lens keys patched narrowly and the eye offset
      admitted as the tab save did, stored result equal to the old route's for orbit, lens and both;
      (C) `core/settings/notice_keys.notice_touches`, and the dialog and Themes tab listeners read leaves (lead's
      fix: an absent family activation leaf stays absent so the canonical default still decides).
      GUI thread, median ms, padded synthetic profile: curated Save Camera 235 to about 71 (Shockwave Grid), 203
      to 53 (Extruded Bubble); Keep View 45 to 7 and 40 to 5. What is left in curated Save Camera is two
      `resolve_preset_payload_settings` calls and the preset file's `json.dumps`. A view-only commit no longer
      re-normalises the whole section. Not verified: curated Keep View, Extruded Spectrum, the real profile and
      drive, the real dialog's listener time (read counts only), the feel on the real Studio (lead, next
      real-window check).
    - [ ] Slice 1 side defects, each fixed inside the slice that touches its owner: `backup_settings` has no product
      caller (slice 2 names the restore owner, then it goes); the Settings-tab save writes the Custom cache and the
      section as two revisions (slice 3's change set); `_ensure_widgets_defaults` stores the raw `widgets` root
      without normalising and `_write_migration_backup` writes non-atomically (slice 4);
      `tools/settings_window_probe.py`, `tools/waveform_studio_capture.py` and `tools/visualizer_replay/record.py`
      open the operator's real profile (slice 4 moves them to a copied or temporary base).
  - [ ] Preserve and maintain `Spec.md` and its linked visualizer/transition contracts throughout the Settings
    changes (operator, 2 Dec). Keep canonical keys, units, authoring semantics, capability/schema ownership and
    implementation guidance coherent with the final store; update affected documentation in the same slice.
    Storage optimisation must preserve visualizer/transition adjustment and implementation workflows.
  - [ ] Shape it for L0-L7 (operator, 29 Nov: keep the coming changes in mind, for efficiency and to avoid problems;
    `Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md`). SettingsManager stays the one source of
    truth. A write that changes nothing writes nothing and moves no revision (L0-L7's A1 asserts revisions unchanged
    across no-change Settings cycles). One committed change set is one revision and one atomic write even when it
    spans owner files (L0-L7's transaction stages a dependency closure under one revision guard). Change events name
    exact canonical keys, so the planner can classify them without diffing the file. Room for the durable
    preview/Apply/Cancel record and persisted restart requests (the Graphics Backend row) without a second store.
    Opening Settings never rewrites defaults, presets or user-authored files. Writes coalesced on the one writer.
  - [ ] **Bounded self-validation ladder for every persistence slice (operator, 4 Dec; especially when Opus 5.5
    executes it):** keep this short and mechanical rather than turning each slice into a second project. Before edit,
    inventory the exact callers/direct file readers and state the one canonical authority chain:
    `SettingsManager` semantic/notification owner → `JsonSettingsStore` in-memory state+revision →
    `OrderedSettingsPersistence` ordered/coalesced durable writer. During edit, cross only the boundary named by the
    slice; no second serializer, writer, revision source, shadow Settings model or per-feature persistence path.
    Before handoff: inspect the diff, `git diff --check`, search for new direct JSON/file writes and duplicate key
    ownership, run the slice's focused tests plus negative controls, and give one compact receipt. Required negative
    classes over the whole milestone are: unchanged set = zero revision/zero bytes written; one committed change set
    = one revision with exact changed keys; cross-owner fault injection exposes all-old or all-new, never mixed;
    old-one-file → new layout migration plus bounded reverse/rollback recovery; failed flush/error remains visible;
    untouched owner bytes remain byte-identical; profile roots remain isolated. Measure the same synthetic real-sized
    workload before/after. No performance gain may come from weakening atomicity, backups, recovery or notification
    semantics. Update affected `Spec.md`/architecture/guide text in the same slice. A Sonnet/lead audit rereads this
    ladder and reruns its negatives before merge; Haiku may compare caller inventories, plan order and receipts but
    does not decide architecture. If ownership/semantics are ambiguous, stop that slice with the ambiguity named
    instead of inventing a repair.
- [ ] `tools/media_key_matrix_harness.py` waits for an old `[DISPLAY_WIDGET]` window-flag message whose producer
  has been removed. Replace the oracle with the current window-policy evidence and exercise a failing control.
- [ ] Make Linux smoke GL diagnostics readable: `tools/linux_smoke_dist.py` prints only the last 800 characters of
  `glxinfo -B`, cutting off the renderer and sometimes the middle of a line. Both Xvfb builds on 23 Nov passed;
  their logs show implausible virtual VRAM figures (4294848057 MB and 914948 MB). Report the renderer and GL version
  directly, with the full probe retained on failure. Keep the render and settings admission checks.
- [ ] Make live-check monitor rejection actionable. In the 23 Nov Spectrum smoke `20261123_native_draw_swap_smoke_custom`,
  `[VIS_ROUTING]` prints `requested_screen=0` with participating screen 0 but rejects the physical binding as
  unavailable; the report then stops at missing worker publications. Include the resolved binding and its rejection
  reason in the receipt so a routing failure can be distinguished from an admitted Visualizer that stopped drawing.
- [ ] Reconcile the raw-thread policy check with the existing PacketMailbox wake thread and its lifecycle
  owner. `tests/unit/test_policy_compliance.py` flags `core/visualizer_engine/packet_mailbox.py:472`.

- [ ] Re-baseline after Qt 6.12.0 (admitted: doc sweep decision 9, 12 Nov): `tools/overhead_baseline.py`'s stored
  baselines and the figures in `Docs/Reference/Benchmarks.md` predate the bump. Run it once on main (lead or Medium
  slot; no load), record new baselines with system usage before the next shared-path comparison. N2.3's Spectrum
  per-frame reads and N1.6's GL-call cuts were measured without a 6.12 baseline: compare Spectrum against the new one.
- [ ] **Replace legacy preset-dependent tests with synthetic fixtures (operator, 23 Nov; cross-suite
  cleanup, independent of the artistic work):** audit existing `tests/`, harnesses and CI for
  any test that reads `presets/visualizer_modes/`, invokes `--preset N`, imports an operator
  preset for schema/roundtrip/preservation or asserts a real preset's name, count, file,
  key/value, rendered pixel, screenshot or response. Convert to synthetic test-owned settings,
  isolated temporary preset-shaped files and controlled recorded/synthetic audio. **Do not
  delete tests merely to pass**: preserve their real schema/serialization/migration/response
  contracts with independent negative controls. The current `test_3d_curated_preset_ownership.py`
  and `test_foundry_nav_and_eb_postport_20261119.py` deserve inspection, not presumed guilt
  without reading. Protect the operator's mutable files; no auto-repair, no pinning or
  replacement of curated presets. New Studio integrations must not introduce any such test.
- [ ] Hidden cross-test dependency on an earlier test's `tmp_path` (lead, 7 Nov): with pytest's
  `tmp_path_retention_policy = failed`, `test_3d_curated_preset_ownership.py::...promotes_missing_owned_temporal_
  and_profile_keys...[shockwave_grid]` (0.7 vs 0.23) and two or three `test_settings_dialog.py` tab-restore tests
  fail; each passes with the default retention, so something process-scoped keeps a path into an earlier test's
  `tmp_path` (a cached preset tree or storage root). The setting was reverted. Find the cache and give each test its
  own root; this may also hide state leaking between tests.
- [ ] Layer L declaration for Waveform Ribbon (`UNPROVEN_HERE`): its box is N5.2h's side defect "Milestone reds of
  29 Nov" in item 8b. Cheap or Medium; no long takes.
- [ ] Studio failing-teardown abort (29 Nov): `test_studio_exit_every_mode[waveform_ribbon]` aborted once under load
  ("Cannot make QOpenGLContext current in a different thread"). The test now releases the surface and evaluator on the
  GUI thread. Cause unproved: the next full isolated suite confirms or reopens it.
- [ ] Order-dependent failure (lead, 28 Nov): `test_qtquick_child_lock_scene.py::
  test_child_lock_is_reset_adjacent_default_locked_and_does_not_retire_geometry` passes alone but fails after the 80
  files that name `themes_tab`/`widgets_tab_defaults`/`widget_descriptors` (twice): `customLayoutClose-clock` is
  visible but not enabled. Find the earlier test leaving process state (likely the same class as the `tmp_path` box
  above), fix it at that owner.
- [ ] The AC-13 remainder (`Docs/Reference/Architecture_Checklist.md`).
- [ ] AC-14, AC-15 and AC-16 (same checklist).
- [ ] The rest of the plan staleness audit of 12 Nov
  (`D:\Temp\Scratch\SRPSS\research\20261112\plan_staleness_audit.md`; its line numbers predate the edits), Sonnet
  drafts and the lead decides:
  - [ ] One owner for the border material (1.7b, 1B.8's M3 and M4, 1B.9's last box) and for 1.9 against 1B.9.
  - [ ] One root-cause box for the state that leaks between test files in one process (item 3's side defect,
    section 3's "Isolate active Widget Theme state", the M3c context-menu and gesture reds, 1C.3's crash).
  - [ ] Section 3's "Found while ... (record, not yet admitted)" blocks: admit each or move it to
    `Future_Work.md`.
  - [ ] Findings written as boxes (the R-175 block, 7.1's "Open:" lines, 1B.8's theme-authoring numbers): one
    step each, the figures to their evidence document.
  - [ ] "Learned levels still in other modes" (section 3): per mode, the root-cause, contract, fix, guard and
    evidence steps.
  - [ ] 1.7a's first two boxes against M1, M2 and M2b: delete what those landed.

### Item 7. Load session of 11 Nov (run; figures in `Docs/Reference/Benchmarks.md`, "Load session, 11 Nov")

Receipts: `.artifacts/evidence/performance/load_session/20261111_load_session/driver_receipts.json`.

- [ ] Waveform Preset 4 is still over the 8 ms render budget under game60 on the worker (10.4 ms median,
  `reflection` 1.7 and `ribbons` 1.9 ms the largest stages): a P3 input (item 8b, N5.4), not a P2 fault.
- [ ] Side defect, `tools/visualizer_live_check.py`: on the worker run with a Settings round trip the age chain's
  medians are nonsense (`publish_to_swap_ms` and `consumed_age_at_sync_ms` medians about -48,500 ms, p90 sane):
  records from before and after the round trip (a new worker generation, a different clock origin) are mixed.
  Report ages per generation, or only for the steady window before the first round trip as the help text says.
- [ ] Review the uncovered cases in the Watchlist ("Load runs the 11 Nov session did not cover") when admitted.

### Item 8. §8 Accepted-mode follow-ups

- [ ] Complete the Bubble performance-parity check in section 8.

**Then:**

### Item 8b. The native core: one C++ core for everything we draw; Vulkan the default, OpenGL selectable

Decisions with their reasons: `Docs/Future_Work/Native_Core_P3_Decisions.md` (D1 to D11 decided)
and `Docs/Future_Work/Graphics_Backend_Decision_2026-11-05.md` (its 12 Nov addendum says what is superseded).
Records: P1 `Native_Core_P1_Spike.md`; P2 `Native_Core_P2_Engine_Design.md`, `Native_Core_P2_Phase_Boundary_Audit.md`,
`Native_Core_P2_Closeout_and_P3_Entry_2026-11-09.md`; attribution baseline
`tools/baselines/overhead/2026-11-11_4658981b.json`; SMP seam
`Docs/Future_Work/ShittyMusicPlayer/03_PCM_Source_and_Native_Core_Seams_2026-11-09.md`. Research outside the
repository: `D:\Temp\Scratch\SRPSS\research\20261112\native_core_capability_matrix.md` (which mode uses what) and
`native_core_qrhi_gaps_and_conventions.md` (every OpenGL dependency with its routes; the conventions).

**Standing rules of this item (not boxes):**
- A port is done when it has (a) single-sampled pixel parity on OpenGL against the Python renderer it replaces
  (`tools/visualizer_replay/owner_render_parity.py`) at the widened run set (variants `a` and `b` and every Choice
  offer: `tools/conventions_identity.py` `mode_runs(mode, offers=True)`; never presets), (b) the same scene on Vulkan in the hidden host against the
  native OpenGL result, within a tolerance the port states, (c) the frame trace and render-thread figures beside
  the Python path's with zero calls holding a Python thread state, (d) Settings, Studio and engine-worker parity
  and the mode's own tests green, (e) GPU time per pass and nothing per frame at rest, (f) one bounded Vulkan
  rehearsal on Display 1 by the lead (D10), (g) no rebuild for Settings or Studio work (lead, 14 Nov, from the
  operator's question): the mode's fragment shaders load at runtime from the product's own `.qsb` (baked by
  `tools/regen_qrc.py --shaders`), every Settings-derived value is resolved in Python from the spec and packed by
  the core by reflected name (a settings block re-packed only on a Settings or card change), and C++ holds only
  per-frame and simulation arithmetic; a test adds a settings-only uniform and draws it with no module rebuild.
  Then the Python renderer and its shaders are deleted in the same change (a transition's at the background
  family's switch, N5.2h). Never two permanent renderers.
- Every primitive and service is proved on its own off-screen harness scene (GPU time median and p90, lazy
  creation, no work when dormant, clean retirement); none becomes a second renderer, clock or camera. Read the 3D
  foundation lessons (`Docs/Reference/Transitions.md`) before a 3D slice and append after it.
- A native route required for the original **existing-mode port** is a measured D5.3 service with its
  mandated OpenGL counterpart. Once the original mode is ported and accepted, a NEW optional fidelity
  feature may explicitly require Vulkan features, such as mesh shading, without duplicating that
  extra artwork on OpenGL (operator's D5.3 supersession of 23 Nov). Its absence must be accurately shown
  as feature-unavailable in the Studio while the mode's original OpenGL path stays unaffected.
  No experimental extras change the accepted original appearance or hold up the flip.
- No new 3D primitive is built in the Python OpenGL renderer unless an open defect needs it; new modes are built
  on the native core only (was N1.5), through its generic mode content (N2.9): a new mode is a Python simulation in
  the engine worker (off the render thread, publishing its frame record), its shaders loaded at runtime and its
  spec, with no C++ and no build round while it is iterated to its mock and reactivity goals. Hand-written C++
  for a mode is an optimisation admitted only after those goals are met and a measurement shows the hot path; a
  new GPU technique is a primitive, built and proved once in C++ and then used by every mode as data (lead,
  14 Nov, from the operator's question).
- High-potential primitives are built without an existing consumer; low-potential ones only with an admitted
  consumer (operator, 12 Nov). **Operator refinement, 23 Nov: their preferred artistic result is an
  optional, genuinely music-reactive feature in an existing accepted Visualizer, demonstrated by a NEW
  mutable authored preset, rather than a standalone showcase WebP.** This does not replace the primitive's
  standalone harness, median/p90 GPU timings, validation, dormancy or retirement proofs. All SIX integrations
  in the N6 demonstration box below are **approved implementation work** once their dependencies and modes
  are ready. They must not block native mode-port parity, N5.8 Studio migration, NF (the Vulkan flip), or
  existing accepted modes. Add the feature as an adjustable, real production Studio surface, with visual
  AND musical-response controls; no hard-coded showcase-only effect or on/off-only implementation.
  **ABSOLUTE PRESET TEST BAN:** NEVER use ANY shipped/operator-authored preset as a test input, fixture,
  schema oracle, screenshot golden, hash, saved-value expectation, parity baseline or regression pin.
  That includes all demonstration presets and their slot/file identities. Do not read them in automated
  tests, restore them to an older version, or make a test pass depend on their current contents. Tests
  construct synthetic TEST-OWNED configurations/audio/seeds/files and check the actual feature contracts.
  Presets are mutable demonstration ART, and a human may reauthor them freely without breaking tests.
  The catalogue's "what this makes possible" notes remain in `Docs/Reference/Primitives.md`, with
  underlying resource facts in `Docs/Reference/Scene3D_Resources.md`.
- The protected clip and background commits (ce07b991, 07486d83, 985b9d53) are not retuned while the Python path
  lives; the native background must measure no worse than them before it replaces them.
- The native module is compiled only by the GitHub workflow (operator, 12 Nov; handbook section 8; N0.9): an agent
  commits, the lead pushes its branch and runs the build, the agent never starts one. Frozen builds stay the
  lead's, on GitHub.
- The shared 3D architecture is inside this item, in order (operator, 12 Nov: "definitely put in the 3D work
  needed into the native work plan, in detail and order"): the port rewrites every renderer, so it is decided
  and built here, never afterwards and never twice. The old primitive ids: S3D-1 is N4.b, S3D-2 N4.c, S3D-3 N6.2
  (photo shells N6.4), S3D-4 N6.1, S3D-5 N4.d, S3D-6 N4.h, S3D-7 N4.f1 and N4.f2 with its smoke N6.3 and lightning N6.6.
  The old stage names: P3.1 and P3.2 are N2; P3.3 is N5.2; P3.4 is N5; P3.5 is NF; P4 is N4.f2 (N4.f1 is the fog volume port). What exists in
  the Python substrate and is therefore a port is listed in `Docs/Reference/Scene3D_Resources.md` ("Shared
  Scene3D capability inventory").

**Order.** Section 1's Order is the only global order. N0 to N3 are done but for their leftovers; the boxes below
sit in their tracks (modes, background, primitives), and a track's own listing is not a schedule. SMP remains in
`Future_Work.md`, not an automatic successor to NF, item 9 or the first new Visualizer.

**P2 remainders (the worker is the default; none of these holds N0 to N2 open)**

- [ ] Make the framed-view negative control independent of presentation timing
  (`test_visualizer_owner_engine_worker.py::test_the_framed_view_the_worker_tick_reads_follows_the_owners_controller`).
- [ ] A target that never reveals: decide the bound (the existing loop can retry every six seconds), including
  stopping a failed owner's runtime on a refused reload.
  - [ ] Implement the bound at the owner.
  - [ ] Guard test with a negative control on today's loop.
- [ ] Bubble owner: define Random Group Drift's guarantee before retuning or asserting alignment
  (`test_bubble_reactivity.py::test_group_drift_aligns_non_swirl_bubble_motion[random-x]` depends on the draw).
- [ ] Neon Lake's driver memory at its first draw (`private_other`, about +280 MB committed, mostly not resident)
  is not attributed: read GPU allocations around the first draw.
- [ ] P2-C1 remainder (closeout section 2): a failed high-water admission preserves the last good frame without
  silently changing the worker path; the load part only after the operator's yes.
- [ ] P2-C2 remainder: leases and holds release exactly once across Settings, mode switches, worker death, a
  failed reload and a Visualizer-off run; one worker and mapping at most, no worker cost while disabled.
- [ ] M5 remainder: measure the Studios and the post-failure fallback separately (the in-process and worker laps
  show a first-visit GPU high-water step, not growth).
- [ ] L3 remainder: `collect_ms` with the displays on and under load (the one live reading, 13.5-21 ms over four
  processes, was taken with the displays asleep and the Visualizer parked).
- [ ] L4 residual: a blocked cadence thread fails its session closed at the worker's heartbeat, but the thread
  itself stays in the worker until it returns.
- [~] D1 run (1B.14 harness), lead review of grabbed frames: a mode switch on the engine worker leaves no ghost
  of the outgoing mode after its fade-out (R-184: Sphere, Extruded Spectrum, Waveform Ribbon switches).
- [ ] **"Visualizer swaps are pretty bad into 3D modes (they fade back in long before they are ready to show frames)"**
  (operator, 22 Nov). Obey the fade: the incoming mode's fade-in starts on its first drawn frame (a completion edge from
  the renderer, Python and native alike), never on the swap; until then the outgoing mode holds (fade, never vanish).
  Proof on Display 1 under load: frame-by-frame captures of swaps into each 3D mode (Waveform, Extruded Bubble, Neon
  Lake, Extruded Spectrum, Sphere), no faded-in empty or partial frame; control: the old start-on-swap. Later helper:
  N5.2g's field-job machinery (off-frame preparation with a ready edge) to warm the incoming mode before the swap.

**N0. Decisions, contracts and proofs (design and harness only; can start now)**

- [ ] N0.4's remainder (D5.5 points 2 and 5): the worker's tick calls `widgets/spotify_visualizer/framed_view_camera.py`
  (today only its test calls it) and publishes the finished camera in the mode's native schema; the renderer stops
  building one.
  - [ ] D5.5's test "one owner": no perspective or tangent construction in the native sources or schemas (negative
    control: `tan(fov / 2)` added to a core file).
  - [ ] D5.5's test "resize edge": the packet carries the extent its camera was built for; a frame whose stamp
    differs from the target holds the previous frame (negative control: ignore the stamp, a stretched frame).
  - [ ] Waveform's oracle in `tests/test_framed_view_camera.py` (`_renderer_waveform`) restates the renderer's
    expression: make the renderer and the test call one function, as Extruded Bubble's `parameter_camera` is.
- [ ] Offline Waveform hosts lost their pulse span with N0.4: a controller with no framed view gives `card_span`
  None and the fixed grid (`core/waveform_ribbon_dynamics.py:979,1057,1441`). The driver, the Studio and the foundry
  set one; these do not: `tools/visualizer_replay/waveform_ribbon_motion_audit.py`, `waveform_ribbon_signal_audit.py`,
  `waveform_ribbon_breathing_probe.py`, `tools/labs/waveform_ribbon_recorded_input.py`, `engine_worker_gate.py`,
  `live_engine_gate.py`, `live_engine_cost.py`. Before item 2's reactivity work uses them again:
  - [ ] One helper beside `configure_offline_controller` sets the framed view of the card a host models
    (`resolve_framed_view`); each host above calls it (the worker gates send it as `VIS_SET_VIEW`).
  - [ ] Guard: a Waveform tick in each of those hosts has a view span (negative control: today's hosts have none).
- [ ] N0.6 D6's proof (the record is D6's "As proved" in the decisions document; evidence
  `.artifacts/evidence/native_core/n06/`). The validation layer (Khronos's Windows build in
  `D:/Temp/Scratch/SRPSS/native_spike/validation_layers/extracted/`) is given to the harness process alone with
  `--layer-path`: no registry entry, nothing persistent. Validation is clean apart from Qt 6.12.0's own defects, each
  excused only by its id, text and Qt caller (`native/core/python/vk_validation.py`; owners and sources in
  `Native_Core_N06_N07_Qt_Facts.md` section I): A (`QVkTexture::create` PREINITIALIZED with optimal tiling), B
  (`createOffscreenRenderPass` without an external dependency, only with non-preserving targets), D (Qt Quick's
  `grabWindow` on Vulkan, grab phases only). C (`toVkAccess(TexColorOutput)` write-only) is avoided by priming targets
  at creation and after every readback and is never excused. Owed:
  - [~] The P1 desktop window's alpha, DPI and sleep/wake behaviour, validated by the lead on Display 1 (hidden-host
    results do not close it).
  - [~] **Qt 6.12.1 bump (operator, 1 Dec: bump now).** All four wheels are published. Upgrade the coordinated
    runtime pins and repo venv, rebuild the matching native module and run the deferred validation below; preserve
    the accepted mode references and their affected-layer proof contracts. The existing dashboard must exit before wheel replacement
    because its worker holds the Qt and Shiboken DLLs.
    Previous gate: keep runtime and SDK on 6.12.0 until all
    four matching Python wheels (PySide6, PySide6_Addons, PySide6_Essentials, shiboken6) are on PyPI. The 6.12.1 SDK
    entry already passed an isolated download, checksum, extraction and layout check
    (`.artifacts/evidence/native_core/n06/20261123_qt6121_readiness/`). Once wheels publish:
    - [x] Pick a stage boundary (decision D11): no agent mid-build on `native/core`; agents merged or checkpointed.
    - [x] Change the four pins in `requirements.txt` and upgrade the venv. The first pip install left PySide6 as a
      namespace package; coordinated force-reinstall of the four wheels plus Pdf/WebEngine restored imports and all
      report Qt/PySide/Shiboken 6.12.1. Logs: `.artifacts/handover/reactivity_windows/qt6121_*`.
    - [x] Rebuild the native module on GitHub (run 46638080430, Qt 6.12.1; pyd SHA-256
      `1b844e2544ad2a93643796c857ca3a266f03ebd8e174f83583aa3ad7f49d3eed`).
    - [~] Focused native loader, host and composite tests passed (121); one Vulkan live check of a native mode on
      Display 1 remains Awaiting Validation.
    - [x] With A no longer excused, Vulkan host and composite proof owners passed with validation loaded and zero
      unexplained errors/warnings: `.artifacts/evidence/native_core/n2_2/20261201_qt6121_host/summary.json` and
      `.artifacts/evidence/native_core/n2_4/20261201_qt6121_composite/summary.json`. A is closed for these rounds.
    Existing reactivity P references retain their original Qt 6.12.0 provenance; compare their pixels across Qt patch
    releases with the same major/minor, and across driver, Windows and ABI updates, under the durable-reference
    contract in `Fast_Reactivity_Baselines.md` §11. Preserve device/backend checks, each build's internal ABI
    consistency and exact current-run identity.
    A Waveform 12-frame P comparison passed byte-identically on 6.12.1; its log is
    `.artifacts/handover/reactivity_windows/qt6121_waveform_compare.log`. Do not restamp or recapture references.
  - [ ] The translucent swapchain under a DPI change and a sleep and wake on Display 1 (see-through, the system
    backdrop and glass passed on 29 Nov, D10's gate record; resize ran inside those rounds).
- [ ] N0.3: run the three scenes on Metal when a Metal machine is available (Watchlist).
- [ ] N0.7 remaining Qt 6.12 checks (the rest of 6.12 is researched in `Docs/Future_Work/Qt_6_12_Gains.md`; qtbase and
  qtdeclarative `changes-6.12.0` were unreachable, so the threaded render loop, layers, D3D12/DirectComposition and the
  Windows platform plugin are unread there):
  - [ ] The handoff probe's inherited-state assertion was narrowed from Qt's whole sync to the item's
    `updatePaintNode` (`tests/test_qtquick_native_texture_handoff_gl.py:114-129`) on the statement that Qt 6.12's
    own sync resets the array-buffer binding; no control shows it. Add the control: a sync in which the adopting
    code does nothing, GL state read before and after. If the binding still changes, record it as Qt's; if not,
    restore the whole-sync assertion.
  - [ ] Text: DirectWrite now reads a font's GASP table to choose antialiasing. Compare text crops (a widget title
    and body text, the Settings dialog via the offscreen render route) before and after; a visible change in
    weight or crispness is recorded and judged by the lead.
  - [ ] QML required properties now fail instead of building silently: grep every run's log for "required
    property" and QML component errors (the next D1 run and the next hidden-window test run); each hit is fixed at
    its component.

**N1. Every shader portable, in the existing OpenGL renderer (no C++; can start now)**

- [ ] The beads at the near plane: D4.4's 1.4 px bound is geometric; check the bead shader's near culling and the
  near layer's defocus before the bound is quoted as visible error.
- [ ] Verify the drift programs through fxc/dxc and the Vulkan backend when the native core first runs them
  (D4.7's self-check reports a compiler that breaks the pairs). Other vendors are best effort, never tested.
- [ ] Side defect: `tools/gl_object_ledger.py:84` records only names a create call returns; objects created through
  out-parameters (`glCreateBuffers(1, arr)` in `scene3d/stream.py`, `population.py`, the defocus targets) are
  invisible to the lifecycle tests: record those too, with a test.
- [ ] Side defect: `waveform_ribbon.py:54` (`0.5*(clip.z/clip.w+1.0)`) and `scene3d_spheres.py:197` assume OpenGL's
  -1..1 depth: route both through `viewDepthFromDepthTexture`/the include before matrices are corrected at upload.
- [ ] Side defect (low): `tests/test_qrhi_texture_formats.py` scans `rendering/` only, by the enum's text, so a format
  QRhi lacks under `widgets/` (its shaders included) or reached through an alias passes. Scan `widgets/` too, with a
  control that plants an `rg16f` image layout there.
- N1.4's remainder: the eight scene composites in `scene3d/target.py:125-286` (and their oriented forms) keep raw
  `gl_FragCoord` and are never converted: D5.2 replaces them with a texture node.
- [ ] N1.6 Loose uniforms into blocks across the renderer (`qsb` needs blocks), each group pixel-identical in OpenGL
  before and after and with GL calls per frame recorded before and after (fewer calls is a gain today); `.qsb` baked
  for every backend, not `--glsl 460` only; each group leaves the readiness ratchet in the same change. A group whose
  conversion is not pixel-identical inside one dispatch is converted at its port instead. Order: by first consumer on
  the ladder, not N5's order. Remainder (ratchet 12):
  - [ ] Prove new conversions and ports at the widened run set (variants `a` and `b` and, with `--offers`, every Choice
    offer: `tools/conventions_identity.py`, `tests/test_conventions_identity_runs.py`), first parent against merge.
  - [ ] Convert at its port, not here: Extruded Bubble's traced glass.
  - `rendering/gl_programs/lighting.py` belongs to N4.m: it is not a product shader (no `#version`; only its test
    draws it), and a program that includes it converts it (a 3088-byte block, about 3 KB of resources).
- [ ] D5.3's formats service, its one listed use: the scene target's multisampled velocity attachment
  (`scene3d/target.py`, RG16F kept; RGBA16F would add 127.5 MiB per 4K display at 4x, 255 MiB at 8x). Built with the
  substrate when the scene target ports (N3), or reconsidered if N1.8's resolve-first rule removes the multisampled
  velocity.
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 14): QRhi has no RG16F, so "RG16F kept" cannot be built natively. The native
  velocity is two R16F attachments, the same bytes as RG16F; RGBA16F only if the measurement shows two
  attachments cost more. A biased RG16 is refused: the single MRT clear value cannot encode zero velocity in it.
  The velocity resolve differs by backend (Vulkan averages, OpenGL blits nearest), so velocity resolves through
  the core's own per-sample pass (D14 point 10), nearest, on both.
- [ ] D5.6 row 13's control was not run: fill the widened targets' unused channels with non-zero values in a test, so
  a consumer that reads them fails (the scan and source checks show only `.rg`/`.xy`/`.rgb` reads today).
- [ ] N1.8 Per-sample multisample reads (`sampler2DMS`, `gl_SampleID`): each use resolves first and reads the
  resolve, with stills before and after; a use that cannot is listed for D5.3's per-sample service with the
  reason. The uses (D5.6 rows 7 and 15), one step each:
  - [ ] The composites' shader average over samples (`scene3d/target.py`, `_RESOLVE_GLSL`).
  - [ ] The per-sample OIT composite (`_OIT_RESOLVE_SAMPLES_FRAGMENT`, `gl_SampleID`).
  - [ ] The shaft source (`scene3d/shafts.py`, `_DOWNSAMPLE_SAMPLES_FRAGMENT`).
  - [ ] The background capture's nearest depth over samples (`_BACKGROUND_SAMPLES_FRAGMENT`; Extruded Bubble's
    refraction: the A/B of D5.6 answer 3).
- [ ] Waveform Ribbon hard-codes 4 samples (`rendering/quick/scene3d/waveform.py:381`) and the Oscilloscope 1:
  route both through the scene's sampling owner (N3.1 ports one owner, not three sources).

**N2. The substrate's 2D half and Spectrum (C++; `native/spike_p1` stays evidence, never a shipped renderer)**

Order inside N2 (the numbers stay stable for the documents that cite them): N2.1 to N2.4, N2.6, N2.7, N2.5, then
N2.8. Each leftover's full text is in the Backlog section.

- [ ] N2.2 leftovers (`native/core/python/host_check.py`): the hidden host's stale Qt Quick contents.
- [ ] N2.4 leftovers (`native/core/python/composite_check.py`): the Glass material on the native composite.
- [ ] N2.5 leftovers: the two-block split, audit lows L6 and L8, an activation-deadline side defect.
- [ ] N2.9 leftovers (decision D12): the sampler primitive (N4.a) and the Oscilloscope's primitives.
- [ ] N2.8 leftovers: an empty Visualizer card frame with no renderable mode.

**N2b. The background layer, natively, and the first full rehearsal**

Each leftover's full text is in the Backlog section.

- [ ] N3.8 leftovers (D9 "As built (N3.8)"): D8 row 3's contention gate and the warm-up job class.
- [ ] N5.7b leftovers (D7 "as built (N5.7b)"): the slower-device fallback (glass over the live Visualizer is rejected, D7 point 7).
- [ ] N5.2a leftovers: first-frame pipeline and 4K cost, and a C++ side defect (a refused still draws black silently).
- [ ] N5.7c leftovers: the `[STARTUP_REVEAL]` gate for the native wallpaper.

**N3. The 3D substrate core (C++; harness scenes, no mode yet)**

Numbering kept stable for the documents that cite it: N3.5 (per-pass GPU timing) moved to N2.6, and N3.8 (the job
service) is built in N2b, where its first job (a photo's upload) is needed.

- [ ] N3.1b The four-sample capture cost on Vulkan (D14 point 13). At 4K Vulkan's 4x minus 1x is 0.58 ms against the
  Python path's 0.41 (OpenGL 0.45 is within noise, accepted); `cost_parts` puts about 0.5 ms of it in the capture step
  at four samples against 0.08 ms single-sampled, and cannot split it further. The load-op fast clear is rejected
  (D14 point 12): do not retry it.
  - [ ] Per-run GPU timing inside a content: the GPU timer's scopes around each run of passes on a scene target, each
    core resolve (nearest, and QRhi's resolve at a run's end) and each capture, opt-in with the timer (no queries and
    no work when it is off: `core/diagnostics` rule), reported per scope in the content's state and the frame trace;
    a GPU-free test of the scope list and a harness check that the scopes sum to the surface's time within 5%.
  - [ ] Locate the capture step's 4x cost on Vulkan at 4K on a quiet GPU (`nvidia-smi` recorded with the figures),
    by scope: the nearest pass reading the multisampled D32F, the depth's layout switch (shader read to attachment,
    rule C's prime) before the second run, the second run's load of the multisampled attachments, the second colour
    resolve. Each candidate gets a harness control that removes it (with its pixels judged) before any fix.
  - [ ] Fix what the scopes show, if it brings Vulkan's 4K 4x minus 1x to the Python path's or below with parity
    exact and validation clean; otherwise the figure and its cause go to the lead with the operator's look question
    (4K defaulting to fewer samples).
- [ ] N3.3 leftovers: checkpoint audit 5's findings that D16's "As built after checkpoint audit 5" leaves to the plan
  (still open in source):
  - [ ] L2, a trigger consumed by a record that dispatches nothing: `ModeContent::decideDispatches` advances
    `lastTrigger`, `dispatches` and the fresh key before `recordCompute` may skip the entry (no pipeline, a group count
    of 0, groups past the device's limit). Decide the groups and the pipeline in `decideDispatches` and advance only an
    entry that dispatches; proof: a field-triggered stateful entry whose named group count is 0 for one record keeps
    that record's step for the next, control on the pre-change module.
  - [ ] L3, dispatch totals: only each dimension is bounded; the product of three admitted group counts is not (three
    record counts under at_most 65535 admit 2.8e14 groups, a TDR from an owner bug). Bound the product at admission and
    per record, refused at its edge as the per-dimension limit is; GPU-free test and a harness case refused with its
    reason.
  - [ ] L4, an image's zeros: `compute_passes.cpp` zeroes a storage image from one host `QByteArray` of a whole slice on
    the render thread (up to 256 MiB under `kMaxStorageImageBytes`). Upload them in bands of rows from one bounded block
    of zeros, proved by the copy round's zero reads on a 2D and a 3D image larger than one band; and decide whether
    `UsedAsTransferSource` (only the harness's readback needs it) stays on every storage image.
  - [ ] L5, the harness readback reaching the product: `NativeMode.read_storage` and `storage_data`
    (`rendering/native/mode.py`) are the harness's only; a test that no module under `rendering/`, `widgets/`, `core/` or
    `ui/` calls them, with its control.
  - [ ] M3's draw-side form: one render pass reading a storage buffer two ways (as `storage` and as `instance_from` or
    `indirect`, in one draw or two draws of a run) is admitted, and QRhi keeps one access a resource a pass. Refuse it
    at admission with the reason (or split the run), proved under validation with shader accesses on.
- [ ] N3.4 Transparency and post-processing (D17): source/proof complete; remaining investigation is non-blocking
  (operator, 16 Nov). Consumers retain their own parity, lifecycle and measured-cost requirements.
  - [ ] At Qt upgrades, recheck the private QRhi outside-pass `beginExternal`/`endExternal` contract against Qt source.
  - [ ] Non-blocking, deeper investigation by another agent: use R-232's retained timings, source/trace controls,
    failed avenues and unresolved hypotheses; choose one discriminating gather/control-flow or native-submission
    falsifier before running. Keep detailed evidence and machine conditions. Hardware counters are optional;
    profiler repair is not a prerequisite. No production barrier or tracking exception without proof. If a cause
    is established, verify the repair with both-backend `defocus_cost` and parity; this task does not hold consumers.
  - [ ] Awaiting Validation before a Waveform consumer: repeat `mesh_buffer_check.py --rounds stream_ring` on a quiet
    GPU, record load/clocks before and after, and review median margins plus the D5.3 tail watch. The available-GPU
    proof validates the harness, not quiet-GPU performance admission.
- [ ] N3.6 Lifetime: lazy creation on first use, release at retirement and at a mode switch, device loss rebuilt
  from the last packet, every state combination a pipeline built ahead and warmed gradually (Qt's pipeline cache
  file on Qt's pipelines; the core's own cache for raw ones); the working-set and GPU-memory readings of the P2
  audit rerun on it. On a lost device the Vulkan backend's `VK_EXT_device_fault` detail (vendor fault codes and
  addresses, Qt 6.12) is logged once, so a lost device on a user's machine is diagnosable. The pipeline cache,
  device-loss and release-timing designs are built (research N3 sections 10 to 12; R-268 for the `qqpc_vulkan` file).
  Open from checkpoint audit 11 (`Docs/Future_Work/Checkpoint_Audits_Nov21.md`):
  - [ ] A real loss injection cannot reach: on a really lost device Qt's own renderer rebuild may fail, and Qt then
    retries without the scene-graph invalidation the replacement listens for, so no replacement is made. Mesh
    readiness, M1 and M2 on Qt's threaded loop and L2 are proved at ABI 50 (`native_core/n3_6/20261129_order2_abi50/`).
  - [ ] The window record reads Qt's QRhi device as 0 right after a threaded-loop re-initialisation; read it at the
    next frame (C++, next ABI round), then restore `device_loss_check`'s `qrhi_rebuilt_on_the_new_device` check.
  - [ ] `host_check.py`'s window round puts its invisible window on the default screen: move it to a secondary
    screen, or skip with that reason, as `device_loss_check`'s window rounds do (never Display 0).
  - [ ] M3: the rebuild round also crosses a loss with a mode program that has storage, a scene target, bloom and
    meshes, with Spectrum, and with the background layer and a backdrop. Each frame after the loss equals the frame
    before it.
  - [ ] L1: `rhi_owned.h` states that a wrapper is retired before its QRhi, always: `deleteLater` on a never-created
    wrapper after its QRhi went is a use-after-free in Qt 6.12. `device_loss_check.py` proves that no core wrapper is
    live after `sceneGraphInvalidated`.
  - [ ] L3: a failed cache-file commit is a reported skip, not red in `pipeline_cache_by_rule`, and the plan's "last
    writer wins" says "some writer wins". Run the real-blob round trip when the job QRhi's first pipeline, or the first
    raw `VkPipelineCache`, exists.
  - [ ] L4: `device_loss_check.py`'s release docstring drops the ABI 29 control it never ran; the OpenGL
    `no_wait_inside_the_frame` check is dropped or marked informational.
  - [ ] L5: at each Qt upgrade, recheck `QQuickRenderControlPrivate::resetRhi` against Qt source: its signature, and
    that `initialize()` reassigns `QQuickWindowPrivate::rhi`.
  - [ ] L6: the parent box's lazy creation, mode-switch release, pre-built and gradually warmed pipelines, and P2
    working-set/GPU-memory rerun are still open.
  - [ ] OpenGL windows get no automatic `qqpc_opengl` cache file either (R-268's side finding); left for NF, where
    OpenGL stops being the default.
- [ ] N3.7 The orientation and quarter-turn contract (the scene frame's rotation in the composite) and the
  Expanded Visualizer's display-size targets at 4K (the M6 budget).
- [ ] N3.9 A display move keeps a mode's GPU-held history (1C.2, plan 01 M3c "Display moves retarget the live
  owner"): with one device per window (D6) nothing is shared, so the handoff is a copy through the job thread (D9)
  from the source device to the target's before the target integrates again; a test equal to an uninterrupted run
  (Extruded Bubble's drift first).

**N4. Shared primitives, each against its Python harness, each ported just before its first consumer below
(the unconsumed ones on the primitives track)**

- [ ] N4.b Ribbon and strip (the bounded history buffer, centripetal placement by continuous index, the
  camera-facing width variant, multi-ribbon): Waveform Ribbon.
- [ ] N4.c Compacted populations (sprites and streaks, bounded lifetimes and emitters, compute-driven
  arrangement). Used today by the Disintegrate and Volumetric Dissolve transitions only. **High potential.**
  - [ ] The two transitions port 1:1 on QRhi's own indirect draw (Qt 6.12: `QRhiCommandBuffer::drawIndirect` for
    `scene3d/population.py`'s `glDrawArraysIndirect`; D5.3's indirect service is retired). "Draw the maximum, cull
    in the vertex shader" is built only as the path for a backend that does not report `QRhi::DrawIndirect`.
  - [ ] The port queries `DrawIndirect` and `DrawIndirectMulti` at runtime and records each backend's answer
    (`DrawIndirectMulti` is expected on Vulkan 1.1+, GL 4.3+ and D3D12 only; elsewhere Qt issues separate draws).
  - [ ] D8 plus 7, a QRhi-only build: the harness at one million sprites, the indirect draw against the cull path,
    same pixels, cost recorded.
- [ ] N4.d Planar reflections and rough receivers (Waveform's floor), the scene probe (Extruded Bubble),
  wet-surface masks (high potential). Neon Lake's water reflection is analytic in its own basin shader and needs
  none of this.
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 15): a cube renders as six passes, one render target per face (`setLayer`);
  multiview cannot render into a cube. Rough-receiver prefiltering is the core's own shader, never `generateMips`
  (a linear blit chain). The harness reads every face back on both backends first: face orientation may be
  mirrored between OpenGL and Vulkan.
- [ ] N4.e Heightfields and refined terrain meshes (the authored heightfield resource; Neon Lake's tile-refined
  basin; the grid a dynamic surface field will share).
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 16): vertex-stage sampling uses the binding's `VertexStage` flag with
  `textureLod`/`texelFetch` (QRhi has no feature flag for it); the heightfield is R16F or R32F read with
  `texelFetch`, so 32-bit float filtering is never required.
- [ ] N4.f1 The fog volume port: ported just before its first consumer, like every N4 item. The fog detail march
  (written and tested, runs nowhere in production: too costly at full size in the Python path) is the base of N6.3
  and stays with N4.f2's reduced path.
- [ ] N4.f2 (before Expanded Visualizer M6, see below) Reduced-resolution volumes and P4's
  mixed-resolution soft layers (D8 plus 4): bloom, reflection blur and wide glows at reduced resolution with
  depth-aware upsampling; lines, dots, rims, particles and UI stay at full resolution.
- [ ] N4.g Edge and propagation fields (the Edge Bloom and Capillary Bloom transitions only); sphere impostors,
  shared optics and underwater light (Extruded Bubble).
- [ ] N4.h Shared shadows (one fitted directional depth map, bounded soft filtering, caster and receiver
  admission, measured tiers). **High potential: built without a consumer**, proved on a harness scene; not a
  revival of the rejected Extruded cast shadows, and no mode turns it on without its own review.
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 13): comparison sampling through `QRhiSampler` compare ops on a depth-only
  pass (legal on both backends). The shader branches on `isClipDepthZeroToOne()`. Depth bias is tuned per backend
  and measured, never one shared number (the offset unit is implementation-defined, and Qt sets Vulkan's bias clamp
  to 0). Outside the light frustum is handled in the shader (no clamp-to-border in QRhi).
- [ ] N4.j Backdrop environment (`BackdropEnvironment`: Extruded Spectrum and Sphere's wallpaper reflection), with N5.3;
  the photo half exists (N5.2c).
- [ ] N4.k Light shafts: the shared owner (Neon Lake today) and Extruded Bubble's own second implementation
  merged onto it, one owner (high potential).
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 17): volumes are written by compute (one pass, D16), never by per-slice
  rendering (one pass per slice, and Vulkan 1.1 instance API for slices).
- Topology rule for every N4 primitive (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 18): triangle lists or degenerate strips, never a restart
  index (OpenGL restarts every topology, Vulkan only strips); no wide lines (false on the OpenGL core profile);
  lines and points are instanced quads (D15).
- [ ] N4.l Silhouette shadows (Extruded Spectrum's directional silhouette and Sphere's own pass) as one shared
  primitive, distinct from N4.h; the bendable grid (Membrane, Page Curl); Exploding Tiles' planar shadows and
  particles.
- [ ] N4.m The soft-light array (up to 96 soft lights, `rendering/gl_programs/lighting.py`; written, tested, used
  by a lab only). **High potential: built without a consumer.**

**N5, modes track (one High slot; each box is one port under the port rule)**

Slots (lead, 12 Nov): the first port of each kind, and the heavy 3D ports, go to Opus High; the simple modes go to
Opus Medium, proved frame by frame against the Python renderer with the identity harnesses. A difference that is not
byte for byte goes back to the lead to judge. An audit reruns the port's negative controls and one take per backend
from the cited evidence; it never repeats the full parity sweep.

Rule for every port here (Qt 6.12): where a mode's small instanced batches (bars, specks, snow, sprite families)
are measured above a handful per frame, one pipeline and one indirect call with `QRhi::ShaderDrawParameters`
(`gl_DrawID`, `gl_BaseInstance`, `gl_BaseVertex`) replaces a draw per batch; the port records which backends report
the feature (D3D11 is not stated).

- [ ] N5.1 Oscilloscope (registered on the route and offered on Vulkan). Python oracle:
  `rendering/quick/visualizer/implementations/oscilloscope.py`, `rendering/gl_programs/oscilloscope_program.py`; harness
  `native/core/python/oscilloscope_check.py`; D12 "As built: Oscilloscope", "The pixel tolerance"; evidence
  `n5_1_oscilloscope/`. Open parity and offer boxes: one line in the Backlog section (Oscilloscope parity and offers).
  - [ ] Side defect: the legacy `widgets/spotify_visualizer/shaders/oscilloscope.frag` (and
    its `.qsb`) is drawn by no renderer (its own header says so; the beam files are the mode's shaders now), yet it is
    still the mode's registered fragment (`shaders._ALL_SHADER_FILES["oscilloscope"]`): `preload_fragment_shaders`
    composes it at startup, the route's `_ModeContent.load` reads its pack at every Oscilloscope bind (the program
    ignores it), and `generic_mode_check.py`'s product-pack round admits it as "the Oscilloscope's" pack. Retire it with
    its registry entry once the route no longer reads a mode's pack for a mode with its own program, and move the
    harness's admission check to the beam's packs.
  - [ ] Side defect: Python's `item_pixel_rect` (`rendering/quick/scene3d/
    frame.py`) gives the item one device pixel more than its size at some whole-pixel origins: a card 641 x 361 at
    (803, 517) in a 1920 x 1080 window at dpr 1 gets a SceneTarget rect 642 wide (at (801, 515) it is 641; at (800, 512)
    641 x 362), so its float32 snap misses an edge that is a whole pixel. It is the oracle the card's `scene_item` copies,
    so both renderers agree, but the SceneTarget is a pixel larger than the item. Reproduce: `_card` and
    `_pythons_scene_rect` of `tests/test_native_oscilloscope.py` with `viewport_extent=(641.0, 361.0)`,
    `outer_origin=(803.0, 517.0)`, dpr 1.
- [ ] N5.1 Bubble (registered on the route, offered on Vulkan; parity L and P accepted; D12 "As built: Bubble";
  statistics and eliminated suspicions `Docs/Future_Work/Native_Bubble_Parity_Investigation.md`; tools
  `Docs/Guides/Native_Bubble_Diagnostics.md`; no further tolerance widening). Layer T and the current-source replay of
  the tracked scene-fade inputs remain open.
  - [ ] Post-port (operator, 28 Nov; much later, after the ports): more brightness headroom for Bubble's glowing
    particles. The operator finds them capped below what bright or reactive presets want.
    - [ ] Root cause first: find where the ceiling actually sits. Candidates: the Studio sliders
      (`bubble_particle_glow_intensity` and `bubble_particle_glow_reactivity`, both 0-3 in
      `core/settings/visualizer_mode_settings.py`), or a clamp or saturation downstream (the glow's own clamp, the
      blend, or bloom and tone limits). Name it with file:line before changing anything.
    - [ ] Fix at that point: raise the slider ceilings, or lift the downstream limit so the existing range reaches
      further. Existing levels and defaults look exactly as before, so the same setting value gives the same pixels
      (a hashed before/after on a default preset), and presets are untouched.
    - [ ] Show the new top end on a bright preset and a reactive one, with full-resolution crops of the glow at the
      new maximum: no clipping blocks, no colour shift and no flicker on loud passages.
  - [ ] Layer T on Vulkan (lead, Display 1): median and p90 and tick-to-publish match the Python OpenGL control; the
    tail is heavier (frames over 16.7 ms 27, 39, 27 against 11, 16, 18), all of it after rendering ends, not sync or
    recording. Evidence `.artifacts/evidence/visualizers/{bubble,spectrum}/live_check/20261120_*`,
    `.../bubble/live_check/20261121_layer_t_root_cause/figures.txt`. Lead, 28 Nov: a post-port optimisation item, not
    a parity gate; it waits behind the ports with the rest of this box's timing and cost rows.
    - [ ] Attribute the residual Vulkan late frames at the Qt request and frame boundaries (paired HUD suppression
      showed no consistent reduction). Compare the request-to-frame gap with recorded GPU clocks when the residual
      repeats. Measure GUI sync before considering changes there. Timing receipt in
      `Docs/Future_Work/Native_Bubble_Parity_Investigation.md`.
    - [ ] Fix at the owner if it is ours, then three Vulkan runs and three OpenGL controls back to back; accept when
      Vulkan's late frames fall within the control's spread. If it is the driver's or Qt's, record it in D12 and ask
      the operator. Then Bubble's own T tools (its diagnostics guide).
  - [ ] Attribute the remaining non-isolated masked tie verdict at mode-switch input 337 for offer directions 2 and 6
    (persists after R-242 at display and overscan). Check the fade values at the owner and the composite edge before
    changing either path. Use the proof in `Docs/Future_Work/Native_Bubble_Parity_Investigation.md` and retain the
    operator's intended fullscreen density and breathing improvements.
  - [ ] GPU median and p90 per pass at 2560 x 1440 against the Python renderer's (checklist 11); 4K is measured (D12).
  - [ ] Ambience-off reads higher than ambience-on at 4K: variant b differs from variant a in many settings, so measure
    one frame with only the ambience switched (`bubble_check.py` `COST_RUNS`).
  - [ ] Native OpenGL is about 5 % slower than the Python renderer at the full 4K frame: input to the optimisation gate.
  - [ ] Conditional optimisation gate (operator, 16 Nov; after accepted parity and the per-pass cost check, before
    NF): name the measured Bubble-owned cost and its baseline first; a no-change result closes it. Full text
    (baseline, music matrix, exact-fidelity and speed proofs) in the Backlog section.
  - [ ] The D1 rehearsal (lead, rule (f), D10): one bounded Vulkan run on Display 1 through `tools/d1_run.py`, the
    Usu wallpaper and a recorded clip, ambience on and off. Needs Display 1 on (`--list-displays`).
- [ ] Non-blocking (does not hold the Bubble port): prove Bubble's rule-(a) scatter is the two-compiler case directly.
  Render Python's Bubble with the GLSL the qsb pack emits (the pack's GLSL variants in place of the composed source)
  over the `replay` recipe and show the steady residual collapses (from 2,430 one-level pixels, worst 34 a frame).
- [ ] Audit the fast-proof merge 79a5d1fe7 (Opus Medium): `tools/pixel_tolerance.py`'s M1 groups and density, the
  cheaper judge's equal-verdict proof, the reference cache key, the native-only and stream-player paths, and layer
  L's coverage of positional members.
- [ ] Waveform travel-speed reactivity (operator; additive to its native record): the mesh's
  travel has no reactivity control for its speed. Add ONE range slider (two handles): its low end is the minimum
  speed at the least energy, its high end the maximum speed at the highest energy, and the speed between follows
  the overall music energy (wired to real energy, calibrated on recorded music, never pinned at either end). Attack
  is faster than decay and the decay is gentle (both exposed as options with those defaults). Check for a missing
  base speed and idle speed; audit these controls so they complement rather than conflict. Every preset's default stays exactly what it is now (Settings spec system,
  `core/settings/visualizer_mode_settings.py`); reaction check with `waveform_music_response.py`.
<a id="n5-6-extruded-bubble"></a>

- [ ] **N5.6 Extruded Bubble residuals** (the port is merged; the mode is native and registered on Vulkan). The
  [native port playbook](Docs/Guides/Native_Port_Playbook.md) owns its shader and pass contracts; references under
  `D:/Temp/Scratch/SRPSS/fast_proof/eb_n56_r251` and `.artifacts/evidence/native_core/n5_6/`.
  - [ ] E8's drift slot shrink: the whole drift window per record is up to 384 KB (limit 2 MiB). Performance work,
    parked with section 1's step 8.
  - [ ] Confirm each of these was judged at the merge's P and T, and open a box for any that was not: whether the
    ABI 46 hold (`consumed_sequence` shows the main process took a frame, not that the core read it) ever fires on
    the long takes; the five named approximations (a rebase's old steps at the smaller capacity, the `drift_out`
    relayout edge, the probe cube with no depth, a held geometry key leaving draws reading stale `drift_out`, the
    near layer's edge with no shells); whether to omit the scene depth and resolve in both renderers.
  - [ ] N3.9 for Extruded Bubble: its drift history across a display move was checked only by reading, and nothing
    registers `on_state_lost` for it. Prove it at N3.9's box.
  - [ ] The coverage alternates' whole-take Python references, one 30 s take each: audio block size 0, 2, 3 on
    ragdoll; collision scope 0, 2 and drift direction 4, 5 on human_heavy1; drift direction 0, 2, 3, 6, 7 on
    nightsolong. EB has no native stream player, so the ABI 42 draw skip with drift from the cold start is not
    exercised natively.
- [ ] N4.f2 (the reduced-resolution layers; Waveform and Extruded Bubble are native), then Expanded Visualizer M6
  (4K acceptance, plan 01) may run.
- [ ] N5.5 Neon Lake residuals (the mode is native and registered on Vulkan; the lower strictness of the proof
  guide's section 5 applied).
  - [ ] Neon Lake draws 63.1 a second on Vulkan (Display 1, no load, 12.63 ms swap gap median, p90 22.52, no
    hitches) against 89.7 for the Python route on OpenGL; Extruded Spectrum and Sphere hold 89-90 on Vulkan. Not a
    stability fault: attribute with the Vulkan path's CPU cost and Neon Lake's GPU budget (section 1's step 8).
    Evidence `visualizers/shockwave_grid/step4_d1/20261129_t_vulkan`.
  - [ ] Name the cause of the fade frames (max 54 levels in the 29 Nov isolation, skyline off on both sides); fix at
    the owner only if it is a structural class (flicker, missing or extra geometry).
  - [ ] F2, the lead's A/B of the Python GL basin cost (`c06a2ff2c^1` against `c06a2ff2c`), once no agent holds the
    GPU. Also unattributed: the Python GL render_mode read 4.84 ms against the pre-flip baseline's 2.33 (conditions
    differed: Display 0 not 1, cpu_others 17 against 8.5, clock 2070 against 2775 MHz); evidence
    `.artifacts/evidence/native_core/n5_5/20261129_n55_t_{opengl,vulkan}/`.
  - [ ] Side notes found before the port, not gates: NVIDIA reports `uTerrainDelta` active in programs that never
    read it (probe `uTerrainOrigin`); the cost probe miscounts aliases; far land at 6x shows a faint checker before
    any paint.
  - [ ] Orbit-save residuals, recorded and not chased (feeds section 1's steps 7 and 8): the store writer's
    `json.dumps` holds the GIL about 6 ms after any settings write; while a Settings dialog is open a view write
    reaches its handler once per changed key (up to 6, about 2 ms each). Evidence
    `extruded_spectrum/orbit_save/20261129_after_*`.
- [ ] N5.3 Extruded Spectrum and Sphere (meshes, lighting, N4.j's backdrop environment, N4.l's silhouette
  shadows; neither uses bloom; no compute). Both are native and registered on Vulkan; the Python renderers stay until the modes' flip. Sphere's earlier 2713 of 2776
  is gone on Display 1 (step 4: 4803 draws of 4805 publishes on Vulkan).
  - **Strictness (operator, 28 Nov):** lower for this port; see the proof guide's section 5, "Lower strictness for the last three ports". Match within reason, then improve fidelity and reactivity freely or keep a good baseline; never incomplete or broken. Extruded Spectrum's reactivity follows Spectrum's and keeps full weight.
  - **Proof economy:** the proof guide's section 5, "Proof economy for a mode port".
  - N4.l as written (one primitive for both modes) is needed by neither: Extruded Spectrum's cast shadow is never
    admitted (`EXTRUDED_CAST_SHADOW_AVAILABLE = False`, R-128) and Sphere's silhouette is ordinary passes of one
    program with the depth clears. N4.j for both is the two-slot `BackdropEnvironment` on two mode textures.
  - [ ] The glow and shafts composite paths at `fade="none"` have never been drawn on hardware; prove them at their
    first consumer.
  - [ ] Sphere's three outtake overlay draws run every frame with every fragment discarded unless the record u32
    that skips an entry (Extruded Bubble's box) is used: cost only; if the lead drops that box, record Sphere's cost.
  - [ ] Recorded lows of the ABI 49 depth-clear entry, fixed at the next C++ change to these files: a null
    `depthClearTarget` sets no reason; the clear's barrier shares the load prime's skip and count; a clear-only swap
    rebuilds the whole target.
- [ ] Spectrum and Spline Curve long-take residuals (ACCEPTED by the operator, 17 Nov, with Bubble; non-blocking).
  Neither mode is retuned and no D12 bound is changed. Evidence and the long-term reference:
  `native_core/longclip_recheck/20261121_<mode>_<take>_display_fix_rerun/`, references cached in
  `D:\Temp\Scratch\SRPSS\fast_proof\references\`.
  - [ ] Spline Curve (`devcurve`) backlog: 6 failed frames of class B (one-level touching pairs in the curve's bright
    core, also seen in Python against itself): human_heavy1 a 2358, 4200; nightsolong a 941, 4194, b 4836;
    anything_mixed2 a 2151. Compare the uniforms and per-fragment colour of one frame Python against native and fix at
    the owner; if it proves a D12 class, the bound is a lead decision with the measured worst stated (a touching pair
    at range 10).
  - [ ] Tool gaps of the owner replay (fix with or before this box, if still true): no Vulkan path (no rule (b) or
    Vulkan hashes); output only at the end of a run (a killed run loses everything); about 3 GB and 28 min per
    one-variant run.
Bubble's tile optimisation and operator-profile 4K baseline are landed (native Vulkan audit H7).
Any later measured Bubble offender follows section 1's optimisation gates; do not repeat the superseded pre-tile
baseline/blanket matrix. Extruded Bubble's independent remaining cost and optics work is 8.4.

**N5, background track (one High slot; transitions grouped by what they share; needs are in the matrix,
section 2)**

The background family (presenter, backdrop, all 28 transitions, N5.2a to N5.2h) is native on both APIs and its Python
route is deleted; the N5.2d, N5.2f and N5.2g designs are in git history and the R-252 / R-253 entries. Standing rules
from them: indirect draw needs no cull fallback (core Vulkan 1.0 and OpenGL 4.0; the core refuses with its reason if a
device lacks it); D5.2 stands, so the core's output reaches the window as a texture and Qt's composite of the kept
surface is the architecture's fixed share (about 0.030 ms at 4K, owner `composite.cpp`), named on each cost row, not
removed.

- [ ] Pre-flip reference pack (operator, 15 Nov: "measure the gain instead of just telling ourselves it is good"). The
  Python renderers' "before" rows for the modes and the five-transition load set are stored (`Benchmarks.md`,
  `tools/baselines/preflip/`); the Python transitions are deleted, so their rows can no longer be added. One script
  (`tools/visualizer_live_check.py`, `tools/overhead_baseline.py`, `tools/preflip_pack.py`) runs the same matrix after
  the flip:
  - [ ] Every Visualizer mode (its default preset) and every transition, on Display 1 at 3840 x 2160, invisible
    saver, recorded music (`anything_mixed2`) over the Usu wallpaper: fps, render time median/p90, swap gap, late %,
    hitches a minute, saver CPU % of a core, GPU ms per frame, RSS and private memory, first-2-seconds frames.
  - [ ] Idle and loaded. game60 is only with the operator's yes on the day, 10 minutes at most, lead only.
  - [ ] Step 8 reruns the matrix on Vulkan and on native OpenGL as each mode's optimisations land and reports the
    gain per row in `Docs/Reference/Benchmarks.md`.
- [ ] N5.2h The background family on OpenGL (D10 point 4; route cost at its owner): native in production, the Python
  route deleted. Left:
  - [ ] Hitch rows on Display 1 (step 4, 29 Nov, no load, all 28 at 2160p, `tools/baselines/preflip/20261129_step4_hitch_*`):
    Vulkan 26 of 28 pass, OpenGL 23 of 28. Neither is a flip blocker (Vulkan is no worse than OpenGL). Left:
    - [ ] Particle gaps on both APIs: 5 gaps to 66 ms on Vulkan (144.5 fps), 3 on OpenGL (123.6 fps). Over the
      33 ms stability line: root-cause at its owner.
    - [ ] Single first-frame or one-off gaps: Blinds 43.65 ms (Vulkan, first frame); Block Spins, Glass Shatter,
      Exploding Tiles and Page Curl 35-52 ms once each (OpenGL). Attribute (warm-up or run start) before fixing.
    - [ ] The five-transition load set under load: through the scripts under whatever load is running (step 8).
  - [ ] Not proven: an article commit landing inside a transition run in an after-session (R-262's class). Watch.
  - [ ] Side defect ("Milestone reds of 29 Nov"): Waveform Ribbon's layer-L declaration leaves at least 31 delivered
    settings unclassified and 63 of a half's 168 frames undrawn, so `tests/test_native_record_identity.py` holds it in
    `UNPROVEN_HERE`. Classify every delivered setting and draw every declared pass, then remove it from the set.
- [ ] First-entry resource preparation residual: Waveform's floor PNG/slope decode still runs on the GUI edge;
  Shockwave Grid also builds its basin mesh there. Attribute these with step 6, using the latest audit I/G6 findings.
  The earlier 3.9 s all-at-once native pipeline build is superseded by the landed gradual warm-up.

**NF residuals (the flip is done, operator 29 Nov; these are needed fixes, section 1's step 6 slot)**

- [ ] N5.8 residuals (the Studio, release media and `NativeFrameCapture` draw through the screensaver's route on both
  APIs; evidence `visualizers/shared/studio_native/20261129_*`):
  - [ ] Capture tools still on the GL offscreen surface: `studio_drag_profile` (measures the Python cost),
    `studio_shape_capture`, `waveform_studio_capture`; verify current callers and move any surviving GL-only paths, or delete
    them if now caller-dead; the Python renderer deletion has already landed. Check exact current callers.
  - [ ] The product's hidden host is screen-sized (3840x2160 here) and kept until quit: every Studio snapshot reads
    back the full frame, and the Settings process holds a second Vulkan device. Read back only the snapshot's rect,
    and release the host when the Studio closes (step 8, deferred performance).
  - [ ] On Vulkan a failed Studio host quits Settings (`host_or_quit_quick_window`), losing unsaved edits, and records a
    failed Vulkan start when no window presented yet. Ruling: the Studio refuses to open instead.
  - [ ] Latent: `StudioWindowSurface` builds `NativeStudioViewport` without checking `NATIVE_MODE_IDS` (a new mode
    must register natively before its Studio); inspector-only Studios still create native items in `prepare()`;
    `StudioVisualizerRoute.held_factories` maps every held mode to `StudioReflection`.
  - [ ] Side defects: the Python Studio's Extruded Bubble preview is darker (mean 42.8 against 86); Extruded Bubble's
    drift beads differ native against Python on a still (up to 240 levels, 34k pixels); Spline Curve's Studio differs
    from the Python Studio by 18 levels on thin edges (the route by 1); the first Studio in a process shows
    "Analysing..." until its analysis lands.
- Reference: the backend setting is Settings -> Display -> Quality, "Graphics Backend" (Vulkan by default, OpenGL the
  fallback; pre-row profiles moved to Vulkan once). Tools that copy the operator's profile (`d1_run`, the live check)
  run Vulkan with no flag; pass `--app-arg=--graphics-backend=opengl` for an OpenGL run (`preflip_pack` pins OpenGL
  where a row names none). A frozen build and live run only when the operator calls one.

**N6. Primitives planned but never built: native only, on the primitives track**

- [ ] N6.1 Dynamic surface field. **High potential** (water, ripples, pools, melt, any reactive surface; Neon
  Lake's water and SMP surfaces could use it): a bounded GPU height and velocity grid with impulse injection and
  damping, a displaced mesh with true normals, reflection distortion driven by it (with N4.d).
- [ ] N6.2 Static scene geometry and materials. **High potential** (what turns a mode into a place: floors,
  walls, wells, simple skyline and tunnel slices, with roughness, bevel and contact shading, built once and
  kept). Operator, 28 Nov: a likely later help for modes like Extruded Bubble whose framing has very little room in
  which it renders correctly (surroundings that stay right at more poses). Not an EB defect and not scheduled:
  parity and the native core come first.
- [ ] N6.3 Advected smoke and haze on the volume primitive. **High potential** (atmosphere for every 3D scene;
  shares N4.f2's reduced-resolution path).
- [ ] N6.4 Photo-textured shells and planes with real depth. **Low potential until a consumer** (a transition
  or a mode built round the user's photos).
- [ ] N6.5 The opt-in deformable sheet. **Low potential until a consumer.**
- [ ] N6.6 Lightning: procedural bolt geometry and its light. **Low potential until a consumer** (one effect).

- [ ] N6.8 Frost and ice (operator, 20 Nov). **Consumer known:** Extruded Bubble's icy-water look, which reads nothing
  like ice today. A surface treatment: a rime or frost layer (a procedural frost normal and scatter, crystalline
  sparkle), refraction through ice (on N4.d's rough receivers and the scene probe), and an ice-to-water edge on N6.1's
  dynamic surface field. Research first: which parts are new and which are compositions of N4.d, N4.j and N6.1. Then
  its harness proof like the other primitives, then the consumer.
- [ ] N6.7 Dense procedural geometry route (operator, 13 and 23 Nov: `VK_EXT_mesh_shader` for fidelity, not
  merely speed). **Two distinct consumers, with different compatibility contracts:**
  - **Existing Visualizers during their original port:** preserve Python OpenGL -> native OpenGL ->
    native Vulkan parity and all accepted rendering. If mesh shaders subsequently **accelerate/rewrite
    that original accepted rendering**, its QRhi/indirect or compute-cull + indirect twin must
    preserve the same original picture on OpenGL and Vulkan without the feature. Candidates
    remain existing EB beads/bubbles, Neon Lake terrain/culling and Waveform ribbons.
    Proof: original-mode visual parity with the twin, N2.6 GPU median/p90, clean validation.
    A **new** optional artistic effect ADDED after native port acceptance (approved N6 Kelp
    Cathedral, for example) may instead be feature-gated Vulkan-only, with no OpenGL
    reproduction of its *new art*, and disabled without perturbing the base mode.
    Neither class changes existing presets or holds up the native Studio or NF flip.
    N6.2 scene geometry and N6.3 smoke remain shared primitive candidates; their
    new artistic consumers are in the N4/N6 approved integration box below.
  - **New modes authored only after the Vulkan-default flip:** may explicitly require Vulkan and
    `VK_EXT_mesh_shader` when it enables their intended geometry and fidelity; **no OpenGL or non-mesh twin and no
    pixel-parity obligation to an implementation that never existed.** Selectable OpenGL remains for existing modes,
    not as a mandated renderer for new Vulkan-only modes. Modes requiring unavailable capabilities are visibly
    unavailable with an accurate reason rather than silently substituted, degraded, or allowed to fail device creation.
    Consumers in order: **Reactive Liquid / Audio Melt Pool first, Concrete Rain second** (their contracts are in
    `Docs/Future_Work/`). Neither is obliged to use mesh shaders for every pass; admit where it helps the authored
    target. Higher fidelity is a valid admission reason without proving that traditional rendering was too slow.
  - **N6.7 bring-up and first consumer order (operator, 4 Dec):** prove the reusable mesh/task pipeline first in a
    focused native harness: feature/limit discovery, shader admission, raw-pass recording, barriers, bounds,
    validation, teardown/device loss and measured cost. **Melt Pool is the preferred first production/artistic
    consumer**, because it is a newly authored Vulkan-native mode with no legacy OpenGL picture or existing-mode
    parity debt; it exercises the capability against the architecture N6.7 was created to enable. Kelp Cathedral
    remains approved eventual work and may use the already-proven capability, but it is **not the foundation or a
    prerequisite for Melt Pool**: using an accepted dual-backend mode merely to prove N6.7 would unnecessarily drag
    EB feature gating, Studio controls and demonstration-preset admission into the primitive bring-up. If Kelp is
    independently scheduled earlier in a genuinely free slot, it may become the first *shipped* consumer, but it
    must not delay, reshape or become the acceptance oracle for the shared mesh-shader service. No change to existing
    accepted EB, presets or OpenGL output.
  - **Native seam:** use the core-owned Vulkan device (D6), enabled feature bits and reported limits; a reusable
    raw-Vulkan graphics-pass service inside the frame driver's existing pass graph, with
    `QRhiCommandBuffer::ExternalContent` and `beginExternal()/endExternal()`, retrieving the current native command
    buffer *after* `beginExternal`. Own `VkPipeline`/`VkPipelineLayout`, descriptor bindings, render-pass
    compatibility, state transitions, resource hazards, deferred destruction and loss recovery through the core;
    create/warm pipelines outside visible `render` calls. Do not introduce a separate frame loop, window,
    compositor, resource owner or per-mode renderer.
  - **Shader admission:** add Vulkan-only `.mesh` and optional `.task` GLSL -> SPIR-V (`SPV_EXT_mesh_shader`)
    compilation and validation, embedded with the native packs; keep existing `qsb` cross-backend
    `.vert/.frag/.comp` checks intact. Never try to cross-compile mesh/task stages to GLSL 430, HLSL 5.0 or
    MSL 1.2. Proof includes compilation failure controls, feature-disabled refusal, live validation and
    synchronisation, bounds/workgroup/primitive limits, GPU timing, teardown, device loss, display changes and
    operator visual acceptance against the authored mock. No raw pipeline is created on devices without support.

**N4 / N6 approved primitive demonstration integrations (operator, 23 Nov; POST-FLIP ARTISTIC WORK)**

**Ordering is non-negotiable:** finish required original-mode primitives, port parity, **N5.8's native Studio
preview/host/capture migration, then NF's Vulkan-default flip** without waiting for any of the additional
artistic integrations. Unconsumed high-potential primitives continue on their independent, non-blocking
primitives track; an approved optional integration is scheduled only **after its host mode's native parity
and native Studio have been accepted**, when its underlying native service is ready. An earlier core harness
may be used to prove the primitive itself, but the new Studio integrations and new presets are NEVER
new NF, Studio-flip, Waveform/EB/Neon Lake parity or existing preset migration gates. Work may proceed in
parallel after those prerequisites if resources allow, in section 1's Order (step 11, before the new modes), without generating a second renderer. Each **approved integration** requires independent
review of its Studio implementation and an authored demonstration preset.

**Common engineering, fidelity, Studio and reactivity admission contract (every integration):**
- Feature must be independently enabled/disabled, using canonical per-mode typed settings and the
  *production* renderer/logical owner, with inactive feature causing no simulation, native draw pass,
  extra analysis, recurring work or allocated effect-only GPU resources. Existing presets, Custom,
  user selection, Studio state and base-mode behaviour are unchanged; there is no global default-on
  surprise, hidden extra clock, second renderer or unsupervised photo/wallpaper replacement.
- **Studio implementation is part of 'done'.** Expose Enable plus adequate and meaningfully independent
  appearance/geometry/colour/material, placement/density, dynamics and music-response parameters
  in the mode's EXISTING Studio through canonical schema/adapter/property admission. Use appropriate
  typed shapes, directions, gradients, colour, quiet-to-peak ranges and intensity curves as supported.
  One toggle or a single overall strength slider is inadequate. Every setting must visibly affect
  the production picture within its admitted range (when enabled), round-trip through Studio preview,
  Save/Cancel, undo/redo, Custom, Settings, preset authoring and restart. No separate Studio renderer,
  bespoke settings source, raw frame-thread editing or inconsistent setting fallback. Give sufficient
  discoverable grouping and explanatory labels so an operator can art-direct the feature in detail.
- **Music response must be authored rather than generic noise**: reuse the existing mode's canonical
  production audio snapshot and sole logical clock. Distinguish sustained musical motion, transients,
  envelope/phrasing and silence recovery where useful, with independent mapping for each
  visually meaningful reaction. Avoid the assumption that all effects should follow bass, a
  lone shared scalar or identical peaks. Controls should provide quiet/peak response, modulation
  strength, sensitivity, attack/decay/recovery, speed or lag and event emphasis only as appropriate
  to that physical component; don't duplicate native DSP or mask the mode's existing musical output.
  Continuous motion should have inertia, no pops, strobe, clipping or reset on the next beat.
- **Visual fidelity bar:** no static substitute for a reactive element, geometry made of conspicuous
  camera-facing cards, identical repeated pattern, broken attachment/contact, depth/sort flicker,
  shimmery aliasing, disconnected reflection/shadow, foreground clipping, overly uniform noise,
  uncontrolled bloom or cheap fullscreen postprocessing passed off as 3D structure. Judge close
  and distant views, orbit/pan, stereo-free depth cues, quiet/medium/loud music, multiple aspect
  ratios, card/fullscreen, DPR, light/dark backgrounds and movements between two displays.
  Preserve readable original composition; never blanket-mask a visualizer with the new feature.
- **Test proof uses NO PRESETS, EVER.** Synthetic test-owned parameter sets (including off/default,
  extremes and unusual combinations), deterministic source/seed/input, fixture-owned audio traces,
  feature-independent base-mode parity, each control's visible or measurable effect, physical
  continuity, life-cycle/retirement/device-loss and performance (CPU/GPU p50/p90 and tail, card
  and 4K, feature off/on) form the automated acceptance. DO NOT test preset format using real
  preset files either: fabricate ephemeral test-owned preset-shaped files if exercising persistence.
  Rendered WebPs, native live sessions and the new editable demonstration preset are **human review
  and artistic evidence only**, never automated image or value goldens. A Studio Save To Preset
  explicitly creates a *new* editable demonstration, preserving all existing authored files.
- **Portability:** a new optional feature that truly requires mesh shaders may be exposed on
  Vulkan only, with specific capability reason and disabled/inapplicable controls on OpenGL;
  the existing base mode retains its original OpenGL/Vulkan parity. Do not fabricate a
  lower-quality OpenGL twin just for the new feature; where shared cross-backend primitives
  already suffice, use them. Versioned lifetime, warm-up, quality tier and bounded populations
  follow the established native core. A primitive may land first with its harness; it counts
  as a *finished approved visual integration* only with the Studio and new preset.

- [ ] **1. Extruded Bubble: Kelp Cathedral (N6.7 mesh shaders if valuable, N6.2 geometry, N4.h shadows,
  existing N4.k shafts).** Build a genuine small underwater kelp habitat in the same scene coordinate
  frame as the bubbles: individually rooted and tapered curved stalks with physically attached
  fronds, coherent variation in height, spacing, branching, shape, leaf size, curl, translucency,
  surface normals, light interception and real depth/occlusion. Spatial composition should
  leave clear routes for the bubbles instead of turning the entire view into a green curtain;
  near and distant kelp should separate naturally as the framed camera moves. Stalk bases
  resist displacement while tips sweep; fronds inherit host-stalk velocity and attachment,
  lag with their own bending/recoil and gradually settle. Water current varies continuously
  across the environment rather than all stalks performing an identical sine-wave dance.
  Reactivity: distinct mappings for slow background current, sustained phrase-driven bending
  and bounded phrase/onset flourishes in tip speed/leaf flutter; quiet scene remains alive,
  peaks have headroom and recovery retains inertia. Never detach leaves, tunnel stalks
  through bubbles without depth, billboard them to the camera, reset old stalks on a hit,
  or conflate their motion with newly spawned bubbles only. Studio: enable, habitat coverage,
  root zones, stalk count/spacing, height, thickness/taper, curvature/stiffness, frond
  density/size/curl, tint/material/transmission, optional shadow/shaft influence and
  orientation; current direction/base speed, sustained bend quiet-to-peak range, onset
  influence, leaf flutter/lag, response attack/relax, spatial coherence and turbulence
  limit. Segments, draw dispatch and shadow participation are bounded by quality.
  **Mesh-shader kelp is a genuine optional Vulkan-only feature if that fidelity warrants
  it; the existing accepted EB remains untouched on OpenGL.**

- [ ] **2. Waveform Ribbon: Smoke Signals (N6.3 advected smoke, N4.f2 reduced-res volumes).**
  Real volumetric smoke emerges from art-directable sources ON the moving ribbons
  (specified edges, points, ends or contact zones) and continues moving in world space
  after emission, inheriting ribbon velocity at birth. Long graceful wisps curl,
  stretch, roll, diffuse and dissipate; density, colour and soft light vary through
  3D depth; smoke properly occludes and mixes with the ribbons instead of behaving
  like flat scrolling texture or general fog. Avoid obvious sprite balls, repeated
  plumes, volume banding, hard depth intersections and a cloud that entirely obscures
  the original lattice. Reactivity: separate baseline ambient trail, sustained musical
  generation/turbulence/vertical drift and a bounded transient accent plume; lingering
  smoke retains history as a phrase ends, no instant reset/disappearance on silence.
  Studio: enable, emitter geometry/position, amount/rate, thickness, lifetime, colour
  gradient/opacity, buoyancy/direction, inherited motion, advection/curl/turbulence,
  diffusion, depth softness, occlusion and quality; independently controllable
  musical emission, curl force, ascent/spread, transient accents and decay/inertia
  mappings. A music-controlled recolour of existing fog **does not count**.

- [ ] **3. Neon Lake (`shockwave_grid`): Rainfall Echo (N6.1 surface field, N4.d wet/rough optics,
  N4.c bounded impacts where needed).** An optional physically coherent layer of
  droplets striking actual basin water coordinates, each creating locally
  propagating, perspective-correct wavelets. Different impacts interfere
  and decay in a bounded height/velocity field; displaced surface normals alter
  genuine nearby reflections with stable spatial correspondence. Near/far impact
  sizes, crests and light/shading must read as water rather than painted rings,
  glowing stickers or fullscreen distortion. Respect the original authored
  shoreline, heightfield brush, analytic baseline reflection and music response:
  no land-crossing rings, moving shoreline or replacement water renderer.
  Reactivity: map sustained musical energy to an evolving rain density/placement
  and wave texture; accents independently increase selected impact energy,
  ring/crown emphasis or local disturbance; preserve distinct quiet, sustained
  and busy looks without hitting a permanent high-water ceiling. Studio: enable,
  density, coverage/strike region, placement seed/distribution, drop scale,
  impulse energy, ring width/speed, damping/viscosity, interference strength,
  detail/crown/spray, wet reflectance/roughness and tint; quiet-to-peak mapping
  separately for strike rate, impact strength, surface propagation and reflection
  breakup, plus transient probability/weight, attack and relaxation. History
  continues across events, bounded for long takes; off is exactly original lake.

- [ ] **4. Waveform Ribbon: Shadow Theatre (N4.h shared directional shadow maps).**
  Moving 3D ribbons cast meaningful, physically attached world-space shadows
  onto the existing floor or a declared receiver. Shadows trace individual
  curved ribbon portions and overlapping silhouettes with convincing penumbrae,
  contact definition, changing distance falloff and plausible light direction.
  Stable across orbit, tilt, zoom, raster size and music-driven geometry:
  no projected grey blob, fake detached double-image, crawling texels,
  peter-panning, acne, or shadow remaining static when the ribbon moves.
  The floor's colour, lighting and existing reflections remain separately
  readable. Reactivity is primarily the *actual* music-driven ribbon
  deformation causing continuously evolving silhouettes; optional gently
  varied shadow intensity/penumbra can respond separately but must stay
  physically coherent with the caster and light. Studio: enable, caster/receiver
  participation and light selection/direction, shadow opacity/colour,
  filtering softness, contact falloff, projection reach, bias within safe
  limits, quality resolution and optional music-controlled shadow
  emphasis/softness with response curves/smoothing. Validate depth-sampling
  and backend bias via synthetic harness; never tie correctness to the
  demonstration preset's ribbon pose or camera.

- [ ] **5. Extruded Bubble: Abyssal Lanterns (N4.m shared soft-light array; optionally
  N4.c compacted populations).** Submerged bioluminescent organisms/clusters
  travel among the existing bubbles. They are real local light emitters:
  near bubbles show moving reflections, transmission/rim shading and
  sensible distance/angle falloff, distant bubbles show less. Light colour,
  size, spatial distribution, softness, grouping and travel speed vary
  enough to make recognisable colonies instead of a fixed array of bright
  dots. Brightness must be energy-bounded to avoid uniform exposure,
  neon fog or strobing; don't assign every particle a full shadow caster
  or duplicate the shared N4.m service. Reactivity: continuous drift
  carries light fields, sustained musical phrases make rolling
  illumination, distinct accents pulse selected clusters with delayed
  fade; genuine bubble lighting changes, not a glow overlay floating
  on top. Studio: enable, population size/cluster density/regions,
  emitter shape/size, colour/temperature/gradient, brightness,
  light radius/falloff/softness, affected geometry, motion direction,
  drift speed/coherence and quality cap; independently controllable
  quiet-to-peak brightness, pulse probability/strength, travel
  acceleration, phrase speed, transient accent and decay. Maintain
  stable identities across source updates and camera moves.

- [ ] **6. Waveform Ribbon: Rain-Slick Floor (N4.d wet masks, planar reflections and
  rough receivers).** Actual floor-space patches of damp and shallow pooled
  water, with irregular believable contours, roughness gradation,
  varied micro-normal relief and wet/dry transitions that retain
  visible floor material. Reflected ribbon silhouettes must originate
  from current world-space ribbon positions and respond to camera
  movement, floor normals and wetness: sharp in calmer deeper areas,
  blurred/broken over rough thin films. Light grazing across wet
  edges should show sensible specular variation, not solid black
  mirror plastic or random circles pasted over the frame.
  The *wet patch geography is fixed in the environment*, not a
  beat-synchronised flashing mask. Music: the moving source ribbon
  produces corresponding moving reflections; optional bounded
  micro-disturbance changes local ripples/roughness/reflection
  breakup with sustained phrasing and gentle transient emphasis
  while the wet coverage itself remains anchored. Studio: enable,
  coverage/seed/patch density/scale/irregularity, wet and dry
  tint/roughness, film-depth impression, micro-normal strength,
  glancing highlight and reflection strength/blur, distortion
  anisotropy and quality; separate response intensity, quiet/peak
  disturbance, transient detail, attack and smoothing/recovery.
  Reject spatially disconnected reflections, sliding/teleporting
  puddles, uniform polished mirror and postprocessing pretending
  to be surface physics.

- [ ] **7. Bubble: Ice Chunks.** Add a primitive with varied chunk shapes and slight
  translucency. Give the chunks an optional subtle chill glow and let them break
  into visible fragments that shed particles. Integrate these controls into Bubble
  Studio and prove the effect in the native renderer with a genuinely ice-like Bubble
  preset that shows the shape variation, translucency, fragmentation, glow and particles.

**Do not convert the above checkboxes into mere request fulfilment screenshots.** Their art targets
are concrete quality bars for the live, editable, reactive Studio/production-renderer behaviour; the
recorded demonstration preset is only one freely mutable example of what the canonical controls can do.
For new, genuinely post-flip Vulkan-exclusive modes Melt Pool then Concrete Rain, N6.7's distinct
no-OpenGL-twin policy continues to apply. This optional existing-mode work must not delay either the
port/Studio/native flip or the designated new-mode order.

### Item 9. After the native core: QoL, then new visualizers; SMP separately deferred

Existing-mode ports still obey every cross-backend parity/readiness rule. New post-flip Vulkan-only modes use the
N6.7 Vulkan capability and shader-admission rule instead of a manufactured OpenGL twin.
Operator, 27 Nov: from the next completely new mode on, no OpenGL version is made; on an OpenGL run (chosen or
fallback) the mode is skipped in rotation and greyed in Settings and the Studio with its reason. The next mode
(Reactive Liquid / Audio Melt Pool) is expected to generate its geometry, and texture effects where needed, with
mesh shaders (N6.7). Still some way off. Expanded Visualizer continues
meanwhile (item 3; plan 01, whose section 0 holds the phase ladder and the 4K budgets).

- [ ] Oscilloscope legibility (operator, 21 Nov; after the flip, with the other mode tweaks): a setting that slows
  the trace's apparent noise while it stays reactive and busy. Today every preset moves so fast the trace reads as
  static to the eye. Research first: which motion carries the speed (sample window, refresh of the trace, jitter
  from noise), and how to slow what the eye sees without lagging the reaction. For example, temporal smoothing of the
  displayed trace shape against the reaction envelope, or persistence. Judge it with the music-response traces and
  live rendered motion, never twitch.
- [ ] Before the first new mode's Studio (lead, 27 Nov): one shared spec-to-Studio translator. Every
  `ui/studio/*_adapter.py` copies the same loop over `spec.body_controls` (Slider/Toggle/Choice/Colour into
  `StudioProperty`, decimals from `display_multiplier`, label and tooltip fallbacks, bucket to workspace), and the
  copies have drifted: Oscilloscope raises on an unplaced control, the others skip it or default its workspace; label
  and tooltip fallbacks differ. Move it into `ui/studio/schema.py` with each mode passing only its bucket map, priorities,
  icons and its own extra rows (Custom rows, ScenePath inspectors); each adapter's schema identical before and after
  (compare `build_schema()` output per mode), drift resolved to one rule. Then a new mode's adapter is its bucket
  map, extras, evaluator and recorded inputs.
- [ ] Studio camera saving has two buttons (operator, 28 Nov, later work): "I think there is duplication in save
  camera. The save camera button works well but there is a second button that claims to be involved with saving a
  camera (And tick mark glyph I think?) which is either useless or poorly explained." The second is the toolbar's
  tick, `keepViewButton` ("Keep View", `StudioShell.qml` near line 2961, `controller.keep_view`). It commits the
  previewed lens (FOV) as an undoable edit, and the orbit only when the store's camera policy allows; dolly and pan
  stay previews. Save Camera (`saveCameraButton`, `controller.saveCamera`) writes the preset's starting camera.
  Decide one model: either fold Keep View into Save Camera, or give it a name and tooltip that say what it keeps and
  how that differs. Then check every orbiting mode's round trip (`test_framed_camera_home_round_trip.py`).
- [ ] New native-core modes in this order, after the QoL round and the new primitives (section 1's Order step 12):
  **Reactive Liquid / Audio Melt Pool, then Concrete Rain** (section 7,
  lab and mock-fidelity proof first). Usu Moonscape remains a later, separately admitted long-horizon concept;
  it does not block SMP re-evaluation just because it is listed after Concrete Rain.
- [ ] QoL round, accepted suggestions (operator, 29 Nov; from `Docs/QoLSuggestions.md`):
  - [x] Settings control alignment (landed 5 Dec; the Studio is the next box): every combo box and spin box sits left-aligned in its row like the
    other controls (the earlier centred spin boxes move back), and each combo box is as wide as its longest item plus
    a small style padding, never clipped and never oversized. One rule in the shared styled controls, not per tab;
    check every tab and the Studio at 100 % and 150 % DPI on full-resolution crops.
    Pulled forward (operator, 4 Dec: the lead orders it by best use of context). The border experiment's agent ended
    over 200k, so a fresh Sonnet 5.5 Medium agent (`a3eea4d3e3bee17f4`) takes it, starting from `tools/settings_border_experiment.py` (the
    real-dialog offscreen capture) and the baselines in `references/settings_border_experiment/` as the before-state.
    What those baselines show (lead, 4 Dec): in Widgets > Steam > Appearance the Surface Material combo, the
    Font combo and the Font Size spin box start at one left edge and end at three different right edges, and both
    combos are several times wider than "Inherit" / "Inter" need; the page is one example, the rule
    is for every tab and the Studio.
    - Dispatch gate (lead, 4 Dec): runs are the offscreen capture tool (seconds per page, stills only, no visible
      window) and the focused tests a grep of the changed shared-control names finds. Later use: the tool gains a
      page argument if it lacks one, so the same command is the before/after for any later control change. Cannot
      judge: the Studio (QML) from the QWidget dialog capture (its own offscreen recipe, or reported as not covered),
      and a popup's own width (a combo's list). Everyday check: the capture at 100 % and 150 %. Debt guard: one rule
      in the shared styled controls, no per-tab width constants, no minimum widths pinned in tests, no layout change
      to rows or labels. Pre-mortem: "width from the longest item" computed once at build time is wrong for combos
      filled later (fonts, monitors, presets), so the rule must follow the model, without a timer or a poll.
    - Landed 5 Dec (agent `a3eea4d3e3bee17f4`): styled combos take their width from the model
      (`follow_model_width`, `ui/widgets/styled_combo_box.py`), spin values start at the left, and spin boxes
      stacked in one form column share the widest hint, so none is under its hint and a column ends at one right
      edge (`ui/settings_control_columns.py`, run by the shared Settings style pass). Per-tab width constants and
      the stylesheet widths are gone. Measured on 46 pages at 100 % and 150 %
      (`.artifacts/evidence/settings/control_alignment/20261204_before`, `20261204_after`, `20261205_after_spin`;
      `tools/settings_border_experiment.py --controls` reruns it); the lead checked the pixels. Tests:
      `tests/test_control_alignment.py`, `tests/test_spin_columns.py`.
    - [ ] Left over: the shadow-spin rows keep a fixed 220 px (`_SHADOW_SPIN_CONTROL_WIDTH`,
      `ui/tabs/widgets_tab_defaults.py`), a per-tab constant the rule skips; a column is not re-measured when a
      spin box's range or suffix changes without a style pass; popup list widths and the onboarding pages were
      not judged; the Font combo follows the rule as written (as wide as its longest family name).
    - [x] Four stale tests fail on main before and after this work (repaired 5 Dec, merge `217c313d6`: Qt 6.12 no
      longer emits the old warning, the Linux install script became transactional, the Foundry nav sizing changed):
      `test_qt611_presentation_messages.py::test_windows11_combo_fonts_keep_original_text_metrics_without_native_size_warning`,
      `test_media_controls_surface_and_installer_choices.py::test_linux_installers_have_independent_opt_outs_with_replacement_as_default`,
      the Foundry quick-actions source test (`test_quick_actions_have_explicit_intent_and_do_not_modify_native_runtime`),
      `test_foundry_nav_and_eb_postport_20261119.py::test_foundry_right_navigation_has_its_own_reserved_row`.
      Each is repaired to test the behaviour it names or removed with the reason.
  - [x] Studio control alignment (landed 5 Dec, split from the box above; agent `acc80c468ced908c0`, Sonnet 5.5 Medium, with the density box): the Settings agent could not render the Studio
    in its worktree (no native core there; the offscreen probe failed at `QQuickRenderControl::initialize`). By
    reading `StudioShell.qml`, `studioModePicker` (width 190) and `fixtureBox` (width 230) are fixed widths, not
    model-following. Same rule as Settings: combos as wide as their longest item plus the style padding, spin
    boxes in one group ending at one right edge, values left-aligned. Proof needs the Studio rendered for real
    (the lead's capture on the main checkout, which has the native core), at 100 % and 150 %.
  - Studio boxes landed 5 Dec: the mode and fixture pickers follow their model (`WidestText` in
    `StudioShell.qml`), a panel's value boxes end at one right edge and values start at the left
    (`tests/test_studio_control_alignment.py`, 10 of 11 fail on the old QML). Density is one source,
    `MATERIAL_DENSITY = 0.70` in `ui/studio/theme.py`, for cards, controls, toolbar and title bar; the window
    surface and opaque themes are untouched and the readable-alpha checks still run after it, so a theme whose
    text needs a denser card keeps it. Text contrast before/after over white, black, red and blue backdrops on a
    light and a dark theme: lowest figure 5.9 (raw backdrop colours, no native blur);
    `.artifacts/evidence/studio/material_density/` (captures at 100 % and 150 %, `contrast_before_after.txt`);
    `tools/studio_material_capture.py` reruns it offscreen.
    - Backdrop rule (operator, 5 Dec): "Varied backgrounds for tests should use one of my wallpapers or two for
      light and dark, this is the same request made about the visualizer recording tool". The tool's synthetic
      pattern is gone: it captures each theme over a dark and a bright PERSONALSET wallpaper
      (`Usu_Underwater_Lab_1440p.png`, `656207.jpg`; `--wallpapers` names others). Before/after recaptured that
      way in `20261205_wallpaper/` (the synthetic captures are deleted). Every later capture, probe and brief that
      needs a backdrop uses those wallpapers, never a generated pattern.
    - Decided (lead, 5 Dec, under the operator's "gate/verify only when absolutely neccessery"): 0.70 stands, it
      is the about 30 percent the operator asked for; the lead looks at the real Studio over both wallpapers with
      the next real-dialog check and moves the one number only if a card stops reading as material.
    - [ ] Side defects seen while proving it (cheap slot unless noted):
      `tests/test_studio_scene_theme_independence.py::test_the_scene_is_the_same_under_a_dark_and_a_light_theme[sphere]`
      fails on main with and without this change (the sphere scene reports `preparing`, never `live`, in the
      test's wait; cause not looked at, so it may be a product defect: Sonnet, root cause first);
      Diagnosis (agent `a54111c1b8afdda78`, read-only, 5 Dec): not a wait budget. A paused Studio publishes one
      frame; Voxel Sphere's build has 4 pipeline units and the core makes them under a 2 ms per-record budget
      (`kWarmRecordBudgetNs`, `native/core/src/mode_content.cpp`), so record 1 leaves 1 unit pending and the core
      does not draw until the build is whole. The core's ask for the next record (`askWarmRecord`, ABI 53 H1)
      yields no second record under the hidden host in 60 s; a seek or play makes it `live` within 2 to 5 pumps.
      Settled: a product defect on any host. The core's ask is never issued (`job_frame_requests` stays 0) because
      the Studio's frame says `playing=True` while the transport is paused, and `NativeViewport._after_rendering`
      asks only for a window frame, which does not make the native item record again. A real window is masked
      only by a resize, DPR or theme change, or play; a slower machine or cold cache could stall any mode.
    - [x] Fix (landed 5 Dec, merge `c2117bb9d`; lead's ruling; agent `abaf2a904d84f3cc9`, Sonnet 5.5 Medium): the viewport's
      not-yet-drawn branch re-records the frame it already published, one record per rendered window frame, until
      it is drawn; driven only by the existing after-rendering notice. Not the frame's `playing` flag (it feeds the
      visuals), not the core or its warm budget, not the test's wait. Proof: the sphere case and a new paused-Studio
      test, each with a negative control. Lead then confirms on the real Studio.
      Landed as a re-offer of the held frame (`_offered = None`, `_sync()`): marking the native item dirty alone
      made the core sync but not record, it records only on a published packet. Sphere reaches `live` in 5 pumps
      with 3 re-offers and none after; `tests/test_studio_paused_native_warmup.py`; 53 Studio tests pass on main.
    - [x] Lead confirmed on the real Studio on D1, 5 Dec: paused Voxel Sphere `live` in 2,187 ms, no seek.
    - [x] Side defect, fixed by the lead 5 Dec (diagnosis agent `ad6715804f0415014`): a real leak and two stale
      tests. `StudioShellHost` connected slots that reached the shell to its items' move and reparent signals
      (30 Nov, `1d3104e08`) and never disconnected them, so Qt kept every closed session (shell, bridge,
      controller, edit session, surface). The shell now records each connection and undoes them in `retire`, and
      the slots no longer reach the shell. The two logging tests opened a made-up mode the native-only shell
      refuses (29 Nov, `5a023f75b`); they run a real Spectrum session. `tests/test_studio_switch_rows_click.py`
      imported a helper that no longer exists (could not be collected). Not checked: the visible window path on
      a real exit (same shell code). The Studio test files run after the fix (28 minutes, under load from two
      other jobs): 48 failed, 18 errors, 1132 passed; log `D:\Temp\Scratch\SRPSS\studio_run.log`. Agent
      `a0702475ac3ff0109` (Sonnet 5.5 Medium, worktree, 5 Dec) classes each: caused by the fix, failing before
      it (stale test or product defect), pollution (the made-up `toy_mode` users), or load. Result (5 Dec, merged
      `6d7a72cb6`, `839f4528d`): none came from the fix. Stale tests repaired (made-up modes the native-only shell
      refuses, one frame-trace check, one density check). Product defect fixed by the lead: the Studio snapshot
      capture offered a published frame once, so some modes never drew (11 tests, "did not draw within 600
      frames"); it now re-offers until the record draws, as the live viewport does. The Neon Lake theme check was
      intermittent on renderer draw noise (2/255 on one or two pixels against a single noise sample of 1); it
      samples three times. 211 tests of the affected files pass. Still open, undiagnosed:
      `test_studio_exit_vulkan` negative control no longer crashes at exit;
      `test_spectrum_studio_replay_budget::test_the_studio_sets_the_budget...` frame digest differs; three Studio
      test files print their result and the Python process never exits; the whole Studio set has not been re-run
      since the repairs. Diagnosed and merged 5 Dec (`5f8f9886f`, agent `ac8de74e1db55aeb9`, worktree retired):
      the exit negative control's crash was removed by `3b9938b5b` and `8bf041325` (the render-thread slot is gone),
      so it asserts the live window and host it still proves; the replay-budget reference lacked the motion span
      the Studio has set since `685fd21fd`, so it takes the same span; six files (not three) never exited because
      a test session never closed the kept hidden native host (the product closes it on quit), so the session
      teardown closes it. Found by its run and still failing on main, six files: `test_studio_view_pose_sliders`
      (1), `test_studio_drag_io_churn` (6, a `camera.orbit` release no longer counts a `tab.save`),
      `test_waveform_studio_lifecycle` (2), `test_waveform_studio_editors` (1), and
      `test_studio_exit_single_transition` and `test_studio_mode_switch_bindings` (the Studio refuses to open
      without a native window). Suspected: the camera save fix (slice 6) changed the route these tests pin, or
      regressed a view row. Classed and merged 5 Dec (agent `aa201937a042fb248`, worktree retired; the six files
      and six neighbours pass on main, each run alone). One regression from slice 6, fixed: the view write stored
      pose keys with "Include current camera view" off, where the tab save kept the saved pose
      (`ui/studio/settings_link.py` `_commit_view_only` now declines that case, so the tab save runs; no real row
      could reach it). Stale: the drag and lifecycle tests counted only the tab save; they count either durable
      route and still assert nothing written while moving and one write per release. Unrelated: the response
      editor paint check assumed an opaque panel (the Studio density change of 5 Dec made it translucent; not
      confirmed that it passed before the camera merge), and two window-surface files run alone had no native
      core loaded (a `native_core_loaded` fixture). Lesson for the lead's reviews: a change to a Studio commit
      route runs the Studio drag, lifecycle and view files before merge, not only the new route's own tests.
      The whole Studio set re-run by the lead, 5 Dec, each of the 59 files in its own process, no environment
      changes: every file exits 0, 1201 tests pass, none fail, every process exits. (A Haiku run of the same
      set, agent `a05b8708a2cd37cf9`, was discarded: its driver set Qt's offscreen platform, which puts the
      native path on the software renderer and fails 454 tests that pass normally. A run brief must say the
      tests keep their own windows off screen and the environment is not to be changed.) Was:
      `tests/test_studio_exit_every_mode.py` fails 12 tests and a
      teardown error: the live-counts test reports leaked session objects, the toy-mode tests fail on
      `controller.open()`, and teardown logs `_content_kind('toy_mode')` raising `ValueError` from `window_pixels`.
      `tests/test_studio_header_layout.py` failed on a stale `StudioShellHost` signature (repaired 5 Dec, 37 pass);
      the sphere test needs the compiled core, so it is checked in the main checkout, not a worktree; in the light-theme
      capture the "Preparing the production scene" chip is dark text on a dark chip (seen offscreen only);
      the colour hex input (76 px), brush panel and some chips keep fixed widths.
  - [x] Studio material density (landed 5 Dec at 0.70, amount open above; operator, 5 Dec, small side task): "make the materialed areas about 30% less dense
    in material." Where it is (operator, 5 Dec, with a screenshot of the Studio over a varied desktop): "The
    density excess is mostly in the cards, controls and header zone ... While those elements should still be extra
    legible they mismatch on many themes." So the cards (the two lower panels and their bucket rows), the controls
    (value boxes, slider tracks, pickers) and the header zone (title bar and toolbar row) come down about 30 %
    while staying the most legible surfaces of the window; the outer window material already lets the backdrop
    through and is the reference they should sit closer to. One change at the Studio's material source for those
    roles, not per panel. Goes with the Studio control alignment box above (same capture, same agent).
    - Proof rule (operator, 5 Dec): "Material previews should always have a varied background to judge value
      properly." Before/after captures sit over a varied backdrop (several hues and light and dark regions behind
      the window, as in the operator's screenshot), never a flat colour, on at least one light and one dark theme;
      text contrast on the cards and controls is measured before and after so legibility is shown, not asserted.
  - [ ] **Layout → Context Menu pill (operator, 4 Dec; QoL, AFTER step 7 Settings persistence):** add a
    `Context Menu` pill to the existing Layout tab/pill registry, never a parallel navigation/state owner. It edits a
    canonical ordered set of stable context-menu row IDs with circular checkboxes so users can slim the menu down or
    bulk it back up; migration/defaults reproduce today's menu exactly. Separators collapse around hidden sections,
    no empty submenu remains, and disabling a row means no hidden action/hit target remains. The setting changes only
    menu composition, not the action owners, admission rules or display-generation routing.
    - [ ] Put a live preview beside the controls where the available width permits. Build the preview from the **same
      immutable `QuickContextMenuEntry` descriptors / production composition function** used by
      `QuickContextMenuModel`, with a preview action sink, rather than copying labels or inventing a mock menu model.
      It updates immediately as combinations change, demonstrates separator/submenu collapse and remains inert.
    - [ ] Add **Select Preset** and **Select Layout Slot** as new production dropdown/submenu rows and include them in
      the configurable list by default. `Select Preset` reads the current Visualizer/preset catalogue through its
      existing mutable preset owner and capability/current-mode guards; it never pins shipped preset names/counts in
      tests. `Select Layout Slot` routes through the existing layout/CUSTOM slot owner and profile/display guards; it
      never writes layout files directly. Both use the same retained-menu lazy publication, generation/admission,
      pointer/hover corridor, unavailable/disabled-state and action-dispatch protections as the existing Change
      Transition/Change Visualizer dropdowns. No second selector controller.
    - [ ] Inventory the present menu first (Images, transition/Visualizer choice, Settings, layout edit/save/cancel/
      reset, dimming, Interaction Mode, Exit) so configuration cannot create duplicates. **Optional candidates require
      a later operator choice before admission**: only propose functions that already have a canonical action owner,
      such as Pause/Resume slideshow, a fullscreen-Visualizer/Now-Playing visibility shortcut, or source selection if
      those authorities are cleanly reusable. The two rows above are the only new actions pre-approved here.
    - [ ] Proof: default composition is descriptor-for-descriptor today's menu plus the two approved new selectors;
      every checkbox combination produces stable ordering and separator collapse; preview descriptors equal production
      descriptors; hidden menus still rebuild lazily only on next open while an open menu updates immediately;
      profile/capability/generation guards refuse stale or unavailable selector actions; no-op Settings changes move no
      revision after step 7; repeated open/change/close creates no recurring model/timer work. Use synthetic test-owned
      presets/layout slots, never mutable operator content as a regression fixture.
  - [ ] **Visualizer Capture Studio uses a real SRPSS wallpaper (operator, 4 Dec; QoL):** replace the ugly stock/black
    presentation background used by `tools/visualizer_capture_studio.py` / `visualizer_capture_core.py` evidence with
    `Usu_Underwater_Lab_1440p.png` by default. First locate the existing repo-owned copy and use that canonical asset;
    do not make the tool depend on `C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET\...` at runtime and do
    not silently duplicate the image if the repo already owns it. Feed it through the product-equivalent wallpaper
    fit/crop/background path where practical so captures resemble the actual saver rather than a pasted backdrop.
    Preserve an explicit caller override when a different test/evidence background is intentionally requested. If the
    canonical asset is genuinely absent, fail with an actionable message or add one deliberate repo reference copy,
    never fall back silently to black/stock. The wallpaper is evidence presentation, not an automated pixel golden.
  - [ ] Bubble: outline thickness for the big and the small bubbles, each with a scaling control, in Bubble's Settings
    and Studio (today only Outline Colour exists; the 22 Nov +0.25 px tweak is fixed in code).
  - [ ] Guided Setup: the Ready summary lists the Borderless choice beside the other choices.
  - [ ] Guided Setup: the step label "Interaction" names both choices on its page (for example "Interaction and
    Borders").
  - [ ] Settings dialog theme objects outlive the dialog (accepted 30 Nov). In the operator's 04:49 session, the heap
    frozen at the second reveal held 242,531 objects against 190,067 at the first; 28,563 were
    `ui.settings_theme_spec.Rgba`. Find what holds them past the dialog's close and release them with the dialog.
    Evidence: `.artifacts/evidence/performance/native_audit/20261130_operator_session_0449/logs/screensaver.log`
    (`[GC_POLICY] heap at reveal`). **Operator's condition:** the frozen-GC performance costs must not return
    after the change. The reveal freeze and the post-barrier collection stay as they are, so prove that: compare
    `[GC_POLICY]` slow collections and freeze ms before and after over repeated Settings round trips. Land it at or
    before Live Settings L1: under a live session these objects would be rescanned by every gen2 instead of
    frozen (Live Settings plan section 4A).
- [ ] Very low priority, after the native core and its new primitives (operator, 14 Nov): Extruded Bubble's arctic
  look is flat, with "nothing icey about it": no ice, frost or anything inventive. Rework it once the native
  primitives give it real material tools (frost and ice surfaces, refraction, a sparkle field), not with today's
  parameters alone. Presets are authored content: the work is new EB capabilities, plus authoring that preset with
  them. The lead judges it on showcase WebPs over bright and dark wallpapers.

**The QoL round (operator, 23 Nov; placed before the new modes 29 Nov, section 1's Order step 10):** a
substantial round of product QoL improvements from the remaining current-plan defects and operator priorities.
**This phase includes the post-M4/Theme Studio cross-profile Live Settings milestone in 1B.8**, never ahead of
native/Studio NF. The operator, not an automatically satisfied date, phase counter, or a generic "native flip
complete" gate, decides when SMP is considered, after the new modes. No SMP M0-M10, library, audio playback, ZIP skin or desktop-host implementation is active in this
plan. Its complete deferred implementation order and contracts live at `Future_Work.md` §2.5 and plan 02.
Do not accidentally design out future SMP: `Docs/Guardrails/Presentation_Change_Preflight.md` keeps the small,
host-agnostic architectural invariants binding on current work, without requiring speculative SMP features.

## 1B. Operator defects and requests (11 Nov; backlog under section 1's Order, in this internal order)

Live checklist: every open step is its own box; landed boxes are deleted at merge; keep
`[~]` validation steps and open side defects. Order: the Edit/exit defects, the Studio work, the fullscreen
overlay contract, window material and corners, presets last. Every fix reproduces its failure first; the lead
judges visual items on rendered pixels and audits each branch against the pre-fix code before merging.
**Nothing in this section waits on the operator** (operator, 11 Nov: checks are the lead's work; a remaining
question without a simple test is a Watchlist item, never an open phase). What needs the real product on real
hardware is proven by the lead's harnesses in 1B.14.

### 1B.1 Edit edits the display it was entered on (contract: plan 01 M3c)

- [ ] Side defect (unreproduced): in an ordinary global Edit, closing the Visualizer and then switching mode makes
  `activate_edit_visualizer_profile` return False (`rendering/quick/custom_layout_owner.py`, the `visible is None`
  branch), which looks like a forced runtime reload. Reproduce in a test or rule out.

### 1B.2 Cursor keeps its changed shape after exit until a click (R-183; proof in 1B.14)

The harness reproduced the stuck shape only with Qt's pointer tracking cleared artificially: the real exit path is
unproven.

- [ ] Side defect: when a hovered QML item is destroyed or left, the saver window can keep the hand or arrow
  instead of the Halo until the Halo next re-applies it.

### 1B.4 Shape instrument for Spectrum and Neon Lake (contract: Visualizer_Studio.md)

- [~] `fft_to_bars` has two helper calls per tick (`shape_bar_profile`, `lane_sample_positions`): the lead
  confirms both are in the overhead baseline `tools/baselines/overhead/2026-11-11_4658981b.json` (Spectrum case),
  then deletes this box.
- [ ] Admitted later if wanted (operator's call): a pop-out larger canvas; Spline Curve's layer nodes and Voxel
  Sphere's zone boundaries on the same instrument; Shift axis lock, snapping, double-click reset.

### 1B.5 Neon Lake: all visible land is brush-editable

Contract: `Docs/Reference/Neon_Lake_Basin.md`.

- [ ] Distance-based mesh density was not built (the mesh does not know the eye, and a camera-dependent mesh
  would rebuild and pop): no render shows whether the smallest brush aliases on far land seen up close; render
  it once, and only then decide whether anything is owed.

### 1B.6 Neon Lake: smooth land reaction, Growth and Indents

Contract and measurements: `Docs/Reference/Neon_Lake_Basin.md`. The lead decides when the reactivity is good enough
(operator, 11 Nov).

- [~] Lead's reactivity verdict: watch `indents_p1_heavy1.webp` and one driven showcase per preset with Growth
  and Indents on, beside the music envelope (`tools/visualizer_replay/neon_lake_music_response.py --continuous`);
  write the verdict here (good enough, or the one thing that is still weak) before any further reaction work.
- [ ] Side defect: `tools/visualizer_replay/waveform_music_response.py:63` silently skips recordings without PCM
  (heavy1, quiet_intro*, balanced*) and the report drops those songs without saying so: name them in the report.
- [ ] Side defect: the cost probe does not count GL or Python calls inside modules loaded under alias names, so
  one-session comparisons against an old renderer have meaningless call counts: count by module object.

### 1B.7 Fullscreen Now Playing: one geometry contract with the Media widget (plan 01 M3c)

Contract: plan 01 M3c (what stays overlay-specific, with its reason); the old artwork-factor bridge is in
`Docs/Architecture/Persisted_Input_Compatibility.md`.

- [ ] The safe-area edge guides are no longer drawn in Fullscreen Edit (as in ordinary Edit); confirm that is
  wanted or restore them through the ordinary guide owner.
- [ ] Evidence gap: no side-by-side render of the Media widget's own Edit beside Fullscreen Edit (it needs an
  off-screen harness that drives ordinary Edit on a Media card); build it beside
  `tools/expanded_visualizer_evidence.py`.
- [ ] **Now Playing app-mixer volume child (operator, 18 Nov; new request supersedes only the old "no volume rail" HUD design, not the OSD):** add a separate, independently editable volume child inside fullscreen Now Playing using the Media widget's existing volume child presentation, application-mixer volume authority, semantic colours and material surface. **The Volume OSD controls system volume; this new rail controls application mixer volume.** Never substitute one value/endpoint for the other, add a second volume owner/poller, or display a fabricated app level when the existing Media model cannot provide one.
  - [ ] Default placement follows Now Playing's artwork side: just **left of the artwork** when artwork is on the left, and just **right of the artwork** when artwork is on the right; orientation changes and Now Playing movement/resize move the authored default together. The rail remains its own adjustable/movable child under the existing Fullscreen Edit child-geometry, containment, guides, Undo, Save/Cancel and profile persistence rules; respect explicit child offsets rather than re-snapping them on every layout change.
  - [ ] Inherit the working Media volume child's tint, opacity/material, border and shadow semantics; verify surface rendering on bright/dark fullscreen Visualizers without demanding continuous Visualizer captures. Keep system OSD priority and separate OSD geometry unchanged. Test both alignment sides, missing app-volume capability, edit round trips, multiple displays/DPR and ordinary Media parity. Detail belongs to plan 01 M3c's existing Now Playing child contract, not a second fullscreen editor or a new native-core workstream.

### 1B.8 Light themes are practically opaque in the saver (M3 waits behind the native core)

**Material track (operator, 11 Nov: proper transparency on light themes, no inset while keeping the material on
all themes, border materials). One agent, one shader, in this order, each its own reviewed checkpoint.** Contract:
`Docs/Architecture/Card_Surface_Materials.md` ("M1 dark-ink rule"; it also holds M1, M2, M2b and the 12 Nov
follow-ups with their evidence folders).

- [ ] Watch: the "three failures in one long run" were never reproduced in any order of that run's 21 files;
  reopen only if they recur.

- [ ] Accents whose corrected text ink collapses toward the card text: Royal Orchard most (#3e4f2c to #97a08d,
  48 % of its colour kept) and Smoke Quartz; Slate Lavender, Tungsten Blues, Lantern Grove and Riviera Dusk keep
  61-70 % (`.artifacts/evidence/materials/20261111_m2b/ink_rule/accent_collapse_candidates_3x.png`). A theme-authoring matter: these six accents are too dark for a
  dark card; note it for the theme files, no solver change.
- [ ] The accent as a graphic (bars, dividers, icons; not recoloured) is under 3:1 on eight dark themes: Royal
  Orchard 1.44, Tungsten Blues 2.27, Lantern Grove 2.32, Slate Lavender 2.35, Smoke Quartz 2.59, Riviera Dusk
  2.67, Forest Rose 2.89, Nordic Signal 2.89. The same theme-authoring note.
- [ ] Mid-transition frames and a real display for M1, M2 and M2b: a D1 run (1B.14 harness), lead review.
- [ ] M3. With the inner hairline gone, the border stays clearly distinct from the face on the three light
  themes over a busy bright wallpaper and over a dark one (3x edge zooms); no second line inside the card.
- [ ] **Fullscreen Now Playing vs Context Menu underlays (operator, 19 Nov):** the shared wallpaper/dimming material backdrop cannot represent the foreground of an active fullscreen Visualizer. The ordinary Media Control Bar's theme material is accepted and must not regress. **Now Playing is resolved independently:** its optional card and its shared transport bar use semantic **Normal** colour fills with alpha blending directly over the live Visualizer, never false material sampling. Visualizers → Fullscreen Mode → Now Playing has independent **Media Bar Fill Opacity** and **Card Fill Opacity** adjustments (-1..+1, zero = the currently resolved Normal widget-card alpha); those controls affect fills only, leaving outline, separators, glyphs, text, artwork, shadow and timing unchanged. Ordinary Media still uses its own independent material and opacity Style Overrides, including the volume-track-inspired treatment. Validate both fullscreen card on/off, bar/floating, bright/dark and fast-changing Visualizers, Custom positioning, mixed DPI, reset/reload, transitions and original OSD priority; no extra shader/capture or new Media controller.
  - [ ] **Seekbar track and progress-fill surface investigation (do not dismiss):** inspect the ordinary Media seekbar and fullscreen Now Playing seekbar separately for their semantic RGBA fill, alpha/composition and existing material-source availability. Compare a subtle inherited material where the true underlay is available with semantic Normal translucency where it is not; preserve separate track/fill roles, progress legibility, scrubbing hit targets and controls. Decide by screenshots and GPU timing rather than dismissing thin geometry or requiring a new blur pass.

- [ ] Each step: `.qsb` regenerated, the SURFACE block kept identical across its three shader files, one focused
  GPU before/after, lead pixel review on the operator's two wallpapers.

- [ ] **M4 Unified Appearance Theme (operator, 16 and 23 Nov):** independent current-product QoL, after 1B.8 M3 / 1.7b material-border rendering and its proof; also precedes any eventual SMP M0. Consolidate the separately selected Settings and Widget themes into ONE typed, versioned Appearance Theme, one chosen ID and one global selector. Keep separate actual native Settings-HWND and Qt Quick rendering projections. Current linked pairs and mirror generation are transitional, not the desired permanent architecture.
  - [ ] Shared semantic roles with independently authored Settings / Widget / optional SMP scopes: surface colour/material, **surface transparency bias** (neutral 0), border-surface colour/material, **border transparency bias** (neutral 0), **border thickness** and **four-corner curvature** (correct concentric inner edge), plus typography/contrast. The skinning system does not own these global renderers. Neutral user Style Overrides inherit the authored theme value; nonzero user biases are relative adjustments applied once.
  - [ ] Retire roles left unused by the 22 Nov tile unification (System Stats' `metric_surface_color` and its theme role;
    tiles now take `tile_wash`) when the themes are regenerated here.
  - [ ] Borderless on the one unified theme page (operator, 28 Nov): today it sits on only one of the two theme pages;
    it belongs on both, so it lands here when the unification leaves a single page.
    Named by the operator on 4 Dec: the unified page carries two buttons, "Borderless Settings" and "Borderless
    Widgets", each a two-line label in one button (the treatment built with the Borderless Settings box in section 1).
  - [ ] **Semantic completeness alongside unification (operator, 18 Nov):** use the [static source inventory](Docs/Audits/Theme_Hardcoded_Colour_Inventory_2026-12-05.md) to review fixed colours, alpha, tint and independent Settings/widget/fullscreen surfaces, then give missing eligible elements typed roles **where the element genuinely has an authored surface/ink purpose**, especially the Media Control Bar (distinct from the Media card), volume child, branded headers, seekbar track/fill and overlay controls. Seed every new role with the **effective visual value the element renders today**, including existing style overrides, so the default unified theme is visually unchanged unless the operator explicitly requests a change. Preserve fullscreen Now Playing’s two fill-opacity biases as neutral-zero adjustments on the resolved Normal semantic alpha, not new standalone colour authority or preset metadata. Preserve shared renderer/semantic ownership and per-element inheritance/Normal overrides; avoid indiscriminate material passes for decorative lines, tiny fills or already-correct surfaces. Prove baseline parity with before/after pixels before re-authoring aesthetics.
  - [ ] **Media application-volume child border thickness becomes semantic at M4 (operator, 19 Nov):** introduce an authored, typed `media.volume.outline.width` thickness role shared by both the vertical track and its filled-level outline, and use the current **2.5 logical px** as the unified-theme baseline. The Widgets → Media → Volume Control **Outline Width** setting, added before M4, must then become an explicit override of that role; an untouched/default value must inherit the theme instead of freezing all users at 2.5 px. Preserve non-default user-authored widths across migration, including zero (intentional no outline). Keep the material-border 20% alpha adjustment and the single-stroke clipping behavior independent of thickness. Confirm round-trip, theme switch/reset, DPI scaling, both alignment sides, Normal/material states and no new renderer or capture.
  - [ ] **Hierarchical sub-semantics (operator, 20 Nov), if architecture and cost allow.** Each role (for example
    border: colour, thickness, surface) has an overarching semantic, and each element (a widget's border, the volume
    child's outline) may carry an optional sub-semantic that takes authority for that element when provided.
    - [ ] Design check first: resolve the hierarchy once, at theme load and on change, into flat per-element values,
      so drawing reads one value with no per-frame lookup chain. Record the cost (zero recurring work) and the
      precedence: element sub-semantic, then role semantic, then theme default, then user Style Override where exposed.
    - [ ] Defaults: no sub-semantic is authored where today's look comes from the role. Where an element differs today,
      its sub-semantic reproduces that, so the regenerated themes render as now (pixel comparison per theme).
  - [ ] **Theme-authored legibility guard per eligible surface:** evaluate a typed semantic on/off (and inheritance precedence) for the guard/legibility panel, resolving theme default -> user Style Override if that component exposes one -> material child, with no duplicate shader or capture. Defaults mirror **current effective per-component states**: the ordinary Media card keeps its guard; the volume child and Media Control Bar do not have theirs restored by accident. Do not apply a global switch that disables guards on unrelated cards or sacrifices necessary contrast; prove light/dark/bright-scene ink accessibility and independently configurable card/child guards.
  - [ ] Regenerate curated themes semantically into the new format; preserving old bundled .srtheme/.srwtheme pairs byte-for-byte is not required. Retire the duplicate catalogues/mirror sync after accepted projection. Convert user-authored themes and Custom values in a bounded one-time importer where possible; otherwise back up the originals and report a safe fallback. No silent deletion of personal files.
  - [ ] Prove dark/light/material themes, Settings, Context Menu, Media and ordinary widgets; neutral and non-neutral surface/border bias, border width/curves, flat/material fallback, DPR 100/125/150/200%, real bright/dark backgrounds, hot selection, legibility and no extra underlay capture. The M3 material-border pass and native corner constraints remain independent renderer contracts. See SMP document 05.
- [ ] **Theme Studio (operator, 21 and 23 Nov; supersedes "Studio only at SMP M10"):** independent current-product
  theme authoring, after the native core work, the flip (NF), its follow-ups and M4; do not bring forward SMP M0. One visual editor for the
  unified Appearance Theme at the quality of the Visualizer Studios: live rendered previews of real Settings, ordinary
  widgets, Media, the Context Menu and fullscreen overlays on light and dark backdrops at real DPR; edits of every
  semantic role and sub-semantic (colours, materials, face and border transparency bias, border thickness, curvature,
  typography, legibility guard) with an inheritance inspector, one-click revert, undo and redo, Save and Cancel, and
  export and import through the production theme loader. It renders through the production theme renderer (no second
  renderer, no per-frame theme parsing) and edits appearance only. SMP M10 later adds skin authoring and the SMP
  Full/Compact previews to this same Studio. Design: `Docs/Future_Work/ShittyMusicPlayer/05_Theme_Skin_Studio.md` §5.

- [ ] **L0-L7 Transactional Live Settings across ALL profiles (operator, 23 Nov; after M4 and Theme Studio,
  within the QoL round, section 1's Order step 10; operator, 29 Nov: before Melt Pool and Concrete Rain):** move from unconditional Settings-open display teardown
  to **unchanged runtime on open/close**, canonical SettingsManager-driven scoped live updates, correct
  capability-local retirement when enabling/disabling whole widget/Visualizer/provider features, and
  bounded re-admission. This is an **approved implementation task**, NOT already implemented and NOT
  a native-core/Studio/NF gate; it does gate Melt Pool and Concrete Rain (operator, 29 Nov). **The frozen-heap GC policy must be redesigned for
  it** (operator, 30 Nov): today every Settings visit's teardown is the policy's thaw, collect and re-freeze, and
  Live Settings removes that moment (plan section 4A, gate A9). **One complete technical plan:**
  `Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md` (phases L0-L7,
  owner map, impact classification, security, test fixtures, proof and failed alternatives).
  - [x] L0, static half, merged 5 Dec (agent `a5dc11bb921e2fb96`, Sonnet 5.5 Medium, read-only; five citations
    spot-checked by the lead): `Docs/Future_Work/Live_Settings_L0_Impact_Map.md`. What it shows: every Settings
    open is one fixed full stop (`engine.stop`, modal `exec()`, replacement runtime) with no code deciding what a
    change needs; widget families, feeds, accessibility, input, shadow and theme settings are read once per
    generation at `bind`; a Visualizer renderer gets its values only at mode activation; transitions and several
    `display.*` keys are already re-read per use; live seams that exist are the Visualizer mode and preset
    crossfade, `retire_widget`, and the logical park/resume; every named harness patches the dialog out, so none
    exercises a live path. Still unknown (in the map, with reasons): what consumes the `accessibility` and `input`
    projection, `timing` beyond `interval`, the exact delay of a transitions edit, whether the Visualizer worker
    keeps its own copy of common and audio keys.
    Lead's rulings on its open questions (5 Dec):
    1. `cache.*`, `queue.history_size`, `workers.*` and the four start-time graphics keys are outside live apply by
       definition: they take the explicit restart rung. No live work is spent on them.
    2. A per-mode Visualizer edit uses the owner's existing same-mode activation; the fade rung only where the
       change would visibly jump. No second route into a running mode.
    3. The manager's widgets snapshot stays an immutable projection of one revision. A live apply replaces it and
       hands the affected owner its new config; nothing mutates it in place.
    4. The bind-once guard stays. Live apply is a separate, owner-scoped entry (apply, or retire and re-admit),
       never a second `bind`.
    5. The display manager being gone while Settings is open is today's state, and L1 removes it (modeless
       dialog, runtime kept).
    6. Live consumers subscribe by owner and read leaves; nothing new may depend on a whole-root payload.
    7. CONFIG has no runtime, so it is a target for the session's store semantics only (save, cancel, undo).
    8. The per-display `emit_change=False` write (`display_manager.py:4390`) is treated as a notice gap until L1
       reads it and shows otherwise.
    9. No Theme Studio check belongs to L0; they arrive with L2.
    10. Edits reach the store at once today, with no cancel or journal: the explicit session semantics are L2's.
    - [x] L0, measured half, lead, 5 Dec (20 round trips, Extruded Bubble, D1 invisible, recorded clip; a Settings
      look merge landed on main while the census run was starting, UI code only). Evidence
      `.artifacts/evidence/visualizers/extruded_bubble/live_check/20261205_l0_roundtrips_timed/` and `..._census/`.
      Cost of one round trip today: 5,960 ms median including the 1,500 ms dwell (min 5,827, first 7,994), so about
      4.5 s of stop and rebuild to the reveal; stop 139 ms, runtime barrier 313 ms (first 2,240), dialog barrier
      about 1,525 ms; every trip thawed and re-froze. A full collection at the reveal costs 121-178 ms over
      215k-350k tracked objects and frees at most 135 objects and 0 MB: the cyclic collector has nothing to do
      with the growth.
    - [x] **Growth: about 35 MB of RSS per round trip** (timed run 602 to 1,378 MB over 20; census median 41.5 MB,
      private 35-38 MB), far above R-175's 2.5-6 MB record. Per trip: about 4,980 tracked Python objects (tuples
      2,082, weakrefs 2,071, dicts 783), 3-5 handles, 4.6 main-thread events; no growth in native QObjects or in
      GL accounting. Every retired display generation keeps a `BackgroundRenderItem` and a `QQuickItem` wrapper
      alive, every retired dialog a `QWidget` wrapper (invalid wrappers after 20: QPanGesture 114,
      MediaArtworkImageProvider 20, QWidget 20, BackgroundRenderItem 20, QQuickItem 20). `cpu_cache_bytes` is
      33,177,600, one 3840x2160 RGBA image. Lead's hypothesis, unproven: one 4K image stays with each retired
      generation. Diagnosis by one Sonnet agent (name the owner that holds it, one variable per A/B), then the
      fix, then an Opus Medium audit (retirement and lifetime). L1 keeps the runtime alive, so it removes the
      round trip but not the leak: every remaining restart path would still pay it. Agent `aac288c769bce8a6d`,
      Sonnet, dispatched 5 Dec; L1's design waits for its owner chain.
      Fixed and merged 5 Dec (lead reviewed the diff, a ten-line change, in place of the Opus audit). Owner:
      `_edge_receiver` in `rendering/quick/visualizer/native_route.py` made a new QObject class per window edge
      with the callback in its closure; a class is kept for the process's life, so each one held its edge, the
      retired generation's Background item and that item's 4K image. Now one module class, the callback on the
      instance (`tests/test_window_edge_release.py`, failing on the old code). Lead's 20 trips on the fixed code
      (`.../live_check/20261205_l0_roundtrips_after_edge_fix/`): 797 to 874 MB from trip 2 to trip 20, about
      4 MB a trip, inside R-175's known residual; total median 6,259 ms. The census probe gained a `referrers`
      level (backward closure and roots of surviving wrappers).
      - [ ] Still left per trip, no memory step seen: about 5,500 tracked Python objects (tuples, weakrefs,
        dicts), 12 `QPanGesture` wrappers, one `MediaArtworkImageProvider` wrapper, one `QWidget` wrapper
        (Settings dialog side). With L1's resource ledger.
      - [ ] The same class-per-call pattern, once per process or per Studio (no growth per round trip):
        `rendering/quick/bootstrap.py` (`_StartCompletion`, `_LinuxVulkanFailure`, `_GpuTimingDrain`),
        `ui/studio/presence.py`. Move to module classes when those files are next touched.
    - [ ] The resource gate's "exact counts not flat" (engine workers, processes, mappings) compares against a
      reading taken before the worker starts; take the baseline after the first reveal.
  - [ ] L1, Dashboard first (agent `a3ef5d2643a3c37ba`, Sonnet, dispatched 5 Dec; an Opus Medium audit follows):
    first the harness that drives the real Settings path without patching `exec` (run on today's code it is gate
    A1's negative control), then the engine-owned asynchronous session with no `exec()`: a no-change open and
    close keeps displays, owners and the Visualizer; a changed setting still takes the full rebuild at close; the
    `/s` saver and CONFIG stay on the legacy route. Gates A1 (50 no-change cycles) and A9's no-change half.
    - Operator, 5 Dec (a question, "think about it, not an order"): "You plan to keep the visualizer running while
      live settings are open? Is this ideal? ... For when studios are open however we must pause the visualizer or
      accept a double cost ... when we change items in live settings and come out we do not poison visualizer
      frames, performance or memory usage." Lead's ruling, sent to the agent: kept, not running. The production
      Visualizer is parked for the whole Settings session under the design's Settings parking reason (resources
      and engine retained, no tick, no render, no capture lease), a Studio opened from Settings never unparks it
      (so no double cost), and it resumes at close with rebased clocks, a fenced first frame and a fade. Gate
      additions: its counters and GPU time are flat while the session is open; after 50 cycles the settled
      pacing figures and memory sit within the run's own baseline; the first frame after each resume is current.
      What a parked Visualizer shows: its last frame, slightly dimmed (operator, 5 Dec: "Last frame a bit dimmed
      is a good idea if it can be clean."). Sent to the agent: drawn by the existing presenter on the held frame,
      no work once the fade has settled, no seam at the card's edge, resume ends on a current frame; if it cannot
      be clean inside L1, the plain held frame and a named follow-up.
    - Harness delivered 5 Dec (commit `4a0374d9a` on the agent's branch, merged with L1):
      `tools/visualizer_live_check.py --settings-session cycles=N,...` drives the real Dashboard Settings path with
      nothing patched (invisible dialog), three identity and resource snapshots per cycle, the GC record, and the
      Visualizer's counters while open; `negative=` injects faults a gate must catch; 19 analyser tests. On
      today's code (gate A1's negative control, 2 cycles): windows, manager and worker replaced, generations
      0, 1, 2, a cycle 9.6 s and 8.7 s, a 67 ms collection per close.
    - Findings and the lead's rulings (sent): the only park today is display power, a single boolean that also
      suspends the display's pacer, so the owner gains a composable parking-reason set (Settings, display power,
      covered) and the pacer stays tied to display power alone, untouched; Dashboard displays are topmost, so the
      dialog becomes an owned window of its display (topmost for the session only as the fallback; the displays'
      native state is never lowered); "revisions unchanged" ignores dialog-state keys with no runtime consumer
      (from the L0 map, listed), and a plain open and close must write nothing; one collection per close while
      still parked, measured, the lead rules if 16 ms or more; L1 shows the plain held frame.
      - [ ] Follow-up: the dimmed held frame (operator's yes, 5 Dec), which needs a draw path the park does not
        have today.
      - [ ] The lead's 20-trip run of 5 Dec passed its wallpaper overrides with `--set`, which is Visualizer
        only; the sources were the copied profile's. The memory result stands; use `--setting=KEY=JSON`.
    - L1 built 5 Dec, commit `6ae113da6` on the agent's branch, NOT merged: the 50-cycle gate fails.
      - Holds in 3-cycle runs: displays, windows, render and capture owners and the Visualizer keep their
        identity through open and close, generation 0 to 0, the store writes nothing (browsing writes only
        `ui.last_tab_key` and `ui.last_tab_index`); parked Visualizer does no publish, consume, render, swap or
        native draw (GPU 0.0 to 0.08 % against 6 to 26 %), holds its last frame, photo crossfade keeps running;
        first frame after close is current within 74 to 94 ms; publish-to-swap p50/p90/p99 7.0/9.5/14.7 ms
        before, 7.3/8.5/12.8 after; close collection 8.8 to 11.5 ms; the dialog is owned by a display window
        (option C), never topmost, focus never moves to a display; five negative controls caught.
      - Fails at 50 cycles: private memory +1.72 MB per cycle (limit 0.3), 1182 MB against 1019; publish-to-swap
        p90 23.1 and p99 26.6 ms against 17.1 and 18.9; tracked objects +2,400 per cycle (weakrefs, tuples,
        dicts), not levelling; close collection rises 11 ms to 65 ms (42 of 50 at 16 ms or more). A 9 s dwell
        control grew about 700 per cycle, so the growth follows Visualizer running time; the agent suspects the
        harness's in-process trace recording, unproven, and it does not explain the 98 MB.
      - [x] Isolation (same agent, 5 Dec; harness only, `9a674bfd3` on its branch): the tracked-object growth
        is the census probe's own bookkeeping (`watch_generation` in `tools/live_check_settings_roundtrip.py`
        keeps a weakref and a `destroyed` connection per generation for the life of the process). Rule: no
        50-cycle gate runs with `census`; census is for 3 to 5 cycles. Without it (`plain50_session`) tracked
        counts and pacing pass. What remains is real: private memory +1.4 MB per cycle (limit 0.3; 1054 to
        1178 MB), flat in a no-session control (0.18), and it is the native default heap (+2.2 MB per cycle on
        the map), not Python objects, Qt objects, threads, handles or the image cache. Legacy's known residual
        is about 4 MB per trip. Close collection still rises with the cycle count (9.6 to about 35 ms),
        cause not named. Pacing numbers in these runs are noisy: the operator's Dashboard was topmost on
        Display 1.
      - [x] Bisect (same agent, 5 Dec; harness switches `variant=dialog|park|legacy`, `maps=1`, `6f9825f60` on
        its branch; evidence `split_A_dialog`, `split_B_park` under
        `.artifacts/evidence/settings/live_settings/20261205_l1/`). Native default heap, cycle 3 to 23:
        dialog build and teardown only +23.3 MB (about 1.2 MB per cycle); park and unpark only -11.4 MB (its
        private figure carries one 33 MB step of the photo image cache, bounded). Ruling (lead): the growth is
        the Settings dialog's own build and teardown, older than L1 and below legacy's known residual of about
        4 MB per trip; L1's park path does not grow. L1 goes to review; the dialog's growth is its own box
        below. The legacy run was stopped after 6 cycles (see the Display 0 entry), so "below legacy" rests on
        the known figure, not on this harness.
      - [ ] Settings dialog native-heap growth, about 1.2 MB per open and close, holder unnamed (Qt widgets,
        fonts, pixmaps or PIL). Its own item after L1 merges; L2 (dialog kept and reused, if that is what L2
        decides) may remove it outright, so decide the route there before hunting.
      - [ ] Close collection rises with the cycle count (9.6 to about 35 ms over 50), cause unnamed. Measure
        again once the dialog growth is settled; the 16 ms ruling waits for that.
      - Display 0 breach, 5 Dec (operator: "These tests should be done off screen and captured, not on my D0,
        that's been a project rule for a long time"): a window appeared on Display 0 during the bisect, most
        likely from the legacy run (it patched the session route off, so each cycle stopped and rebuilt the
        displays). The agent never passed `--display 1`; the harness default is every display the profile
        selects. The lead's brief said "Display 1 only" but did not name the flag or forbid the legacy route.
        Runs stopped, no process left.
        - [x] Before any further live run: `tools/visualizer_live_check.py` and
          `tools/live_check_settings_session.py` refuse to start a visible run unless `--display` names a
          screen that is not the primary one; the Settings dialog and any rebuilt display generation are
          placed by the same rule; a test proves the refusal. Until this is merged no agent runs these tools.
          The live-run fixes below: agent `a8094c0f53f97dc90` (Sonnet, own worktree, dispatched 5 Dec after the reset).
          Agent `a2e63038da9ee4798` (Sonnet, own worktree, offscreen only, dispatched 5 Dec on the operator's
          "Dispatch now"); the lead does the first real run.
          Merged 5 Dec (`6a9229b43`): `tools/live_check_display_guard.py`; a visible run exits 8 before anything
          exists unless `--display` names a non-primary screen (primary asked of Qt); rebuilt generations stay
          on it through the saver's process-wide `--only-display`; the Settings dialog is centred on the named
          screen before its first show in both routes (the constructor restores `ui.dialog_geometry`, which a
          profile copy can hold on Display 0, and the legacy dialog otherwise centres on the primary: the two
          real causes of the breach); a Studio window is refused. 14 tests, each mutation-checked by the agent.
          - FIRST REAL RUN, lead, 5 Dec (operator's yes; `--mode bubble --display 1 --seconds 100 --load none`,
            recorded clip, `--settings-session cycles=5,...,expect=preserved`; evidence
            `.artifacts/evidence/visualizers/bubble/live_check/20261205_l1_guard_first/`): the gate admitted
            Display 1, 5 cycles ran, identities and generation preserved every cycle (0->0), close collections
            10.9 to 18.8 ms. Exit 3 with three kinds of failure:
            - [x] REGRESSION from audit ruling F (lead's review miss, caught by the harness): a GC freeze now
              runs at every kept close (`reveal_freeze_edge` at each of the 5 closes). The retry must run only
              when the reveal's freeze was actually skipped for the session (a flag set at the early return),
              never as a blanket call; the unit test passed because it only checked that the call happens.
              FIXED, merged 5 Dec (`31663a936`, agent a8094c0f53f97dc90, Sonnet): the engine sets
              `_reveal_freeze_skipped_for_session` at the early return and clears it when the freeze proceeds; the
              kept close retries only when it is set. Final live run (`20261205_r4_final`, Display 1, 5 cycles):
              exit 0, generation 0->0, `reveal_freeze_edge` once at startup, close collections 10.4 to 18.0 ms,
              private slope 0.0 MB per cycle. Not exercised live: a session opened before the reveal (the one case
              where the retry is legitimate); only the unit test covers it.
            - [x] NEW: "no display window presented a frame while any dialog was open (the photo background
              stopped)". Earlier L1 runs did not report it; what changed is that the dialog now sits on the
              same screen as the display window (before the guard it could sit on Display 0). If a covered or
              modally-owned display window stops presenting, that is what a real user sees on one screen:
              find which (occlusion, the modal owner, the park, or the gate itself) before ruling.
              RULED 5 Dec: the gate misread the park. With the park disabled (`20261205_r2_nopark`) the display
              window presented 76 to 85 swaps per second with the dialog on the same screen, so neither occlusion
              nor the modal owner stops it; a static photo with the Visualizer parked has nothing to present. The
              gate now requires frames between the close and the settle; swaps while open are recorded only
              (`photo_background_open_total`).
            - [x] STILL UNPROVEN: a photo transition (and the clock or other widgets) presenting while
              Settings is open. The agent could not force a transition inside a cycle. Give the harness a short
              rotation interval in its copied profile, hold one cycle open across a transition, and gate on swaps
              during that cycle. Until then the claim that the photo keeps rotating under Settings is not proven.
            - Known: private memory +1.48 MB per cycle (the dialog's own growth, its box above).
          - Not proven until the first real run: that Windows keeps the dialog on the named screen once the
            owned native window is shown; what `os._exit(8)` inside a Qt virtual leaves behind.
          - [x] The hidden `--runner` entry bypasses the parent gate (the runner still refuses a dialog with
            no display). Call the gate there too.
            Done in `448121193`: `guard_runner_entry` gates like the parent and deletes the application it
            created so the product's bootstrap starts clean (seen across one run only).
          - [x] SIDE DEFECT, same rule: `tests/test_no_visible_test_windows.py` FAILS ON MAIN. Windows shown
            outside `tests/_invisible_windows`: `test_control_alignment.py` (four `showPopup()`, from the 5 Dec
            hygiene merge, the lead's miss: this guard was not in the merge's test set),
            `test_qtquick_window.py` (two `show_on_screen()`), `test_settings_cast_borderless_continuity.py`
            (`parent.show()`). Fix each through the invisible pattern; add this guard to every merge's test set.
            Fixed in `3376c11cf` (all three through `keep_off_screen`); the guard passes on main and is in
            the lead's merge set (189 passed, 6 skipped at this merge).
          - [ ] Other tools that can show a window on a real screen with no display rule (agent's list, not
            changed): launchers `eb_live_phases.py`, `run_matrix.py`, `media_key_matrix_harness.py`,
            `perf_measure.py`, `settings_window_probe.py --launch`, `SRPSS_R80_ABC_Runner_GUI_v2.py`; direct Qt
            windows `cursor_exit_native_harness.py`, `flicker_test.py`, `qtquick_*_smoke.py`,
            `visualizer_capture_studio.py`, `studio_material_capture.py`, `settings_native_corners.py`,
            `ordinary_widget_resize_capture.py`. Each adopts the shared gate or the offscreen platform before an
            agent is next briefed to run it; operator-facing GUIs (foundries, editors, recorder) are exempt.
        - Rule for every brief: name the exact flag (`--display 1`), and prefer offscreen capture; a live
          window is used only when the thing measured needs a real swap chain.
      - [x] Lead's review of the diff, 5 Dec. Park path accepted. Five lifecycle points went back and were
        fixed or answered in `10edd0d19` (offscreen tests only, 68 passed, 11 new in
        `tests/test_settings_session_state_machine.py`):
        - A monitor change rebuilt the displays under an open session (the one ungated `stop(exit_app=False)`
          route; legacy had no generation to rebuild). Now deferred in `_on_monitors_changed` and replayed once
          after a kept close; dropped on a rebuild close or exit. Close compares the stored manager identity
          before unparking.
        - A dialog that finished while OPENING left the session, the park and the active flag set forever. Now
          ends through `_abandon_open`.
        - Exit paths had no tests; each new test names the cleanup line it guards (two mutation-checked by the
          agent, the rest not).
        - Likely real cause of the Display 0 window: `_display_owner_window` picks the display window on the
          PRIMARY screen, so Settings opens there whatever the harness was told; the legacy dialog is not
          placed by the harness at all. Product choice stays; the harness guard box above must cover it.
      - [x] Opus 5.5 Medium audit (agent `a695389e7ede61b26`, read-only, 5 Dec; 260k tokens, 8 min). Opus
        behaviour: stayed inside the brief, ran nothing, marked each finding proved or suspected and named
        what it did not trace; no invented defects on the lead's reading. No use-after-free found. Rulings
        (all sent to the L1 agent as one batch, letters A to J):
        - A. Monitor change while the close barrier is sealed is dropped (barrier check before session check).
        - B. Close decision taken before the dialog's second closeEvent and before source deferral ends;
          decide after the dialog tree is destroyed.
        - C. `_on_exit_without_sources` calls `sys.exit(0)` in closeEvent with a live display generation;
          must take the engine's terminal exit.
        - D. State outside the store is unobserved (Visualizer preset files, widget-theme files, the active
          widget theme): one "runtime state changed outside the store" call that forces the rebuild.
        - E. `load()` tells no observer; an observer that raises leaves data changed and not marked dirty.
        - F. A session opened before the reveal leaves the generation unfrozen for life; retry on a kept close.
        - G. Park reason lives only on the owner; record it on the manager like display power.
        - H. AnimationManager not cleaned up on abandon and abort.
        - I. Exit during OPENING: the open resumes and shows the dialog.
        - J. Hollow tests named; no test drives the sealed barrier (the fake dialog is not a QObject).
        - Later rungs, not L1: `_on_settings_changed` acts on the live parked generation (a style fade started
          while parked waits for publications that never come; harmless only while every `widgets.*` key
          rebuilds, so L3 must handle it); a target request during a session only re-focuses and drops the
          target.
      - [x] A to J applied (`0a2bb05d0`; the agent verified each claim, none refuted; 56 mutations killed by its
        count), lead read the product diff, merged 5 Dec (`fa66d3947`). On main after the merge: 199 passed over
        the session, host-binding, engine-lifecycle, store and RSS files (offscreen).
        - Not proven: nothing of L1 has run in a real window since the fixes. The live proof (open and close over
          a running generation, keep and rebuild, Exit without sources, a monitor change during a session) waits
          for the harness guard box above.
        - [x] Debt closed the same day (operator: "We do not like debt"): the outside-store notes were an
          unbounded list for the life of the process; now a count plus the latest reasons, with a test.
        - [ ] Visiting a page that activates a Widget theme with `persist=False` now forces a rebuild at close
          even when nothing was saved (safe by default). Count how often a plain browse hits it once the
          live harness runs; L3 decides whether preview activation should count.
        - Workflow: the agent left about 40 background `sleep` waits running; each one woke it for a turn after
          it had finished. The lead stopped the agent. Briefs repeat the rule: no background waits, stop every
          background task before reporting.
      - Untested live: the Studio opened from a session (by code reading it cannot unpark the Visualizer).
        Side notes: three placeholder QWidget shells per dialog for unbuilt lazy tabs (pre-existing); about 20
        invalid `QPanGesture` wrappers per cycle, origin not traced; cycle 2's photo swaps ran at 10/s
        against 60/s, recorded, not failed.
    - [x] L3 readiness inventory, read-only (operator, 5 Dec: "L3 is valuable, I don't like leaving edge or rare
      cases to chance"). Agent `ad9adbd47be07b559`, Sonnet, finished 5 Dec. L3 is in scope in full; today's
      rebuild stays only as the labelled fallback.
      - What blocks live admission today: `bind_families` and `bind` are one-shot per generation
        (`rendering/quick/widgets/family_binder.py:288`, `:334`); the Visualizer is admitted only from
        `initialize_displays` (`display_manager.py:3289`, `_admit_quick_visualizer` `:3498`);
        `_on_settings_changed` (`screensaver_engine.py:2457`) handles only interval, `display.mode`, shuffle,
        `sources`, `widgets` and `fullscreen_overlays`.
      - L3 boxes, in the suggested order (size S, M, L); each starts after L1 and L2 are merged:
        - [ ] L3-d Mode switch (S): live with rollback today; per-mode edits do not reach the running mode
          (model snapshot).
        - [ ] L3-e Fullscreen overlay (S): mostly live.
        - [ ] L3-c Provider and source (M): photo sources live; Media `set_provider` exists, the Settings
          trigger is not wired.
        - [ ] L3-g Edit commit (M): live except new admissions.
        - [ ] L3-b Visualizer on and off (M): retire exists (`VisualizerHostBinding.retire`), no live admit
          caller.
        - [ ] L3-a Widget family on and off (L): disable only through Edit Save, no re-admit.
        - [ ] L3-h Audio source (M): no settings key and no backend selector yet.
        - [ ] L3-f Display placement (L): no single-unit retire or create; likely stays a rebuild with fade
          (L4).
      - [x] Side defect from the inventory: the old RSS coordinator was not stopped when the sources changed
        (`engine_handlers.py:1023`, also `_initialize_rss_source`); its IO-lane pass kept fetching and writing
        cache until it ended by itself. Now stopped once through `request_stop`. Late results were already
        ignored by identity. Agent `aede4baa3d22fc6e9` (Sonnet), merged 5 Dec, retired; the lead removed a guard
        that existed only for two test doubles. 62 passed; the stop test fails on the old code.
        - [ ] Seen nearby, unchecked: `engine_lifecycle.py:811` clears the coordinator without a stop (probably
          covered by the earlier teardown); during a source change the background refresh timer is neither
          stopped nor re-armed (its task guards by identity). Check both with L3-c.
    - Slots (operator, 5 Dec: could another agent take unrelated work at the same time?): yes. While one agent
      holds Display 1 for live runs, the other two slots take work that needs no display and no timing
      (tests, tools, read-only inventories, design prework).
    - Dispatched 5 Dec, second window (operator: "L1 and beyond"; Codex holds the Linux credential fixes):
      - [x] L1 live proof remainder, agent `abeaa663fd3df4f72` (Sonnet, own worktree, holds Display 1): a photo
        transition under open Settings (short rotation in the copied profile, one held-open cycle, a gate with
        a not-proven result when no transition occurs), the browse census of keep or rebuild reasons, Exit
        without sources in a real window if no product hook is needed. Harness and tests only.
        Merged 5 Dec (harness and tests only, 85 passed; lead read the summaries), agent retired. Evidence
        `.artifacts/evidence/settings/live_settings/20261205_l1_proof/`. New session keys: `hold`, `hold_cycle`,
        `transition=1`, `census=1`, `tab_first`, `exit=1`.
        - PROVEN, photo under Settings (`r1_transition`, `timing.interval` 5 s, dialog held open 20.3 s): two
          crossfades started under the open dialog, one finished inside it (1147 swaps), the image changed
          twice, the display window made 2572 swaps; Visualizer parked throughout (0 publishes, renders,
          swaps), current 80 and 121 ms after close. Control `r2_no_rotation_control` reports NOT PROVEN.
        - PROVEN, Exit without sources (`r5_exit_without_sources`): exit code 0, process gone 0.72 s after
          the call, `reason=settings_exit_without_sources`, no crash files, no orphan of 6 processes seen.
          The popup itself was not shown (the Exit branch was called directly).
        - Census (`r3_census_a`, `r4_census_b`): all 11 tabs visited, every close kept, no reasons. The Themes
          tab's `persist=False` activation does not force a rebuild by itself. Not covered: pages inside a
          tab, and clicking a theme card (L2-a's net-change rule covers the click-and-return).
        - [ ] Not proven: the clock and other widgets updating under an open dialog (no cheap observation).
        - [ ] `r1` fails the private-memory gate (1052 to 1119 MB, allowance 40): cycle 0 pays the first open
          (+96 MB), cycle 1 falls 29 MB. Same fault as the resource gate's baseline box: take the baseline
          after the first cycle. Until then a 2-cycle run cannot pass that gate.
        - [ ] With `first=15` cycle 0 fails identities on `child_processes` (the engine worker had not started);
          the harness should wait for the worker, not for a time. `first=20` avoids it.
        - Noted: the sources tab writes `ui.dialog_geometry` at close (kept; a key with no runtime consumer).
        - Workflow: a fresh worktree has no native module and no `assets.rcc`, so the first run drew the
          degraded display. Briefs for live runs say: copy `release/native_module` and
          `ui/resources/assets.rcc` from the main checkout first, and check the run is not degraded.
      - [x] L2 readiness inventory, agent `a7ebf2e3673de2584` (Sonnet, read-only, no display): today's dialog
        semantics (when an edit reaches the store, Save, Cancel, `SettingsUndo`), the appearance keys and which
        already have an owner-scoped live entry, what a revert journal needs from the store, the Studios'
        launch route. Output `Docs/Future_Work/Live_Settings_L2_Readiness.md`. The lead rules the L2 design
        from it; the L2 build is dispatched after that, then an Opus Medium audit (live-settings rung).
      - [x] Now Playing opacity adjustments (`card_fill_opacity_adjust`, `bar_fill_opacity_adjust`) reported
        dropped by `resolve_expanded_overlay_config`: agent `a42118ad8d43f7dc4` (Sonnet, own worktree) verifies
        first, then a failing test and the fix at the one owner. The claim came from the outside colour
        inventory and is unverified until the agent reports.
        CONFIRMED and fixed, merged 5 Dec (`ae4923faf`): the overlay QML read both under names the resolver
        never supplied, so both were always 0. The resolver projects them and the QML reads the same names;
        the new test fails with the projection disabled. No before and after render (not cheap offscreen).
        Same agent, three tests found red on main, merged 5 Dec, product unchanged: the two raw-profile load
        tests copied a fixture naming another profile, which `0b2cd2886` now refuses by intent (fixture is
        installed under the test's own profile); the fade-through test compared a fixed card with half of an
        800 px offscreen screen (now: smaller than the expanded card). 86 passed. Agent retired.
      - L2 RULINGS (lead, 5 Dec, from `Docs/Future_Work/Live_Settings_L2_Readiness.md`). What the inventory
        shows: no Save, Apply or Cancel exists and every edit is persisted per gesture (Escape saves);
        the store's observer has one choke point but hands out no old value; the runtime reads appearance
        once per generation, and the live entries that exist (five families' `apply_config`, the scene's
        menu and material entries, the Visualizer's same-mode activation) have no settings-driven caller.
        L2 is cut in three:
        - [ ] L2-a, revert journal and net-change close (agent `a7f3e1045d2441f95`, Sonnet, own worktree;
          Opus Medium audit after: persistence). The store hands observers each key's old value; the session
          keeps only the first old value per key (not a settings model, gone at every exit); close counts a
          key only if its value differs from the start; active Widget theme and catalogue compared by
          identity from before the dialog is built (readiness D3, D4); `widgets.global.settings_opacity_adjust`
          joins the no-runtime-consumer keys (D1); `abort_session` clears the dialog pointers (D7); one
          `revert_session()` entry with no UI caller. A store reload makes the journal not revertible.
          Built 5 Dec, NOT merged yet. The agent's finding accepted: the store's change key is `widgets.global`,
          not the leaf, so the Settings Opacity leaf is left out inside the net comparison (`INERT_LEAVES`).
          Lead's miss: dispatched before the readiness document was committed; the agent worked without it.
          Opus 5.5 Medium audit (agent `af52951f7094b14cc`, read-only, 176k tokens, 7 min; behaviour: ran
          nothing, followed the branch tip when it moved, proved or marked suspected, named what it did not
          trace; no invented defect on the lead's reading): no wrong keep on the close path, old values right
          at every write site. Rulings, all sent back to the builder to fix now:
          1. Abort cleared `_settings_dialog_active` before `stop` closed the dialog (a flushed sources save
             could reinitialise sources during exit): clear it after the close, in `engine_lifecycle.stop`.
          2. Revert order lost authored monitor bindings: write one root map per structured root.
          3. Revert's check and journal pop ran outside the store lock: under the manager's operation lock.
          4. Theme re-derive in a `finally`. 5. Old values copied lazily, once per key. 6. A distinct "cannot
             say" sentinel from `peek_store_key`. 7. Revert flushes the dialog's pending tab saves first,
             through the close's own method. 8. The hollow and missing tests it named.
          Same agent also repaired two more stale tests red on main (a profile fixture under the wrong
          profile after `0b2cd2886`; a recorder stub with the old `SettingsManager` signature after `3dec63ea9`).
        - [ ] L2-d, "Revert Changes" control (operator, 5 Dec: "Go with your suggestion including the
          complement"). After L2-b, so a revert visibly returns the display. Decided:
          - Instant apply stays the model: no Save and Cancel pair, no draft copy of the settings.
          - Escape and the close button keep meaning close and keep.
          - One control, disabled until the session has a net change; one confirmation that states the
            count; it calls `revert_session`. Disabled with the reason shown after an import or a reset.
          - The confirmation says what it cannot undo where that applies: saved preset and theme files,
            account sign-ins, cache clears, folder scans.
          - Wiring must cancel each tab's pending coalesced save before the write-back and re-read the
            dialog's controls after it (the engine entry does neither).
          - Label and placement follow the Settings style; the operator judges them from a mock.
        - [ ] L2-e, the complement: Undo covers theme clicks and Arrange Apply as steps (today `SettingsUndo`
          records slider and visual-editor gestures only). Undo is for the last step, Revert for the session.
        - [ ] L2-b, appearance applied to the kept generation AT CLOSE (after L2-a merges; same files). A
          classifier of exact keys to owner entries, unknown keys fail closed to the rebuild; a new immutable
          widgets snapshot replaces the old one; order by risk: scene menu, material and shadow entries, the
          five families' `apply_config`, the Visualizer's same-mode activation issued after the unpark, HUD
          glow and dimming, the Widget theme to the runtime last (its typography context property has no
          setter). Gate: for each family the live-applied projection equals a fresh bind's projection of the
          same store; an appearance-only session keeps its generation. Opus Medium audit.
        - [ ] L2-c, the same entries called per coalesced edit while Settings is open (the display is visible
          behind the dialog). Needs the `emit_change=False` notice gap ruled (readiness D2). After L2-b.
        - [ ] Readiness D8: popups run a nested `exec()` inside `closeEvent` and elsewhere while the display
          generation lives. No defect shown; a live run must open one over a running display (L1 proof list).
        - [ ] Readiness sec. 10: nothing but the dialog's application modality stops on-display Edit during a
          session, and Edit and Arrange share no layout owner token (odd cases 1 and 2 below).
    - [ ] ODD CASES under a live session (operator, 5 Dec: "have we considered how widget arrange in settings
      will work with live settings? Any other odd cases?"). Neither the design doc nor the L0 map names Arrange.
      Today every one of these is safe only because any runtime key takes the rebuild at close; each needs a
      ruling and a test before its rung makes it live. The L2 inventory agent was asked for the facts of 1 to 3.
      1. Settings Arrange (a draft with Apply, Discard, Stay; `ui/settings_dialog.py`
         `_resolve_pending_arrange`): Apply must go through the one commit owner the on-display Edit uses
         (`rendering/custom_layout_commit.py`), never a second route; belongs to L3-g. Open points: Stay
         cancels a close that the session may already have begun; an Apply moves or resizes a parked
         Visualizer card whose held frame has the old size; a widget newly placed in Arrange is an admission
         (L3-a), so Apply can be part live and part admit.
      2. On-display Edit while Settings is open: can it be entered (hotkey, menu) under the owned dialog? Two
         editors of one layout must be impossible; one refuses while the other holds the layout.
      3. The onboarding wizard and Quick Start opened from Settings (their own Arrange, explicit save): a
         nested dialog over a live generation, same question as the Studios.
      4. The Media card stays live while the Visualizer is parked: a track change updates the card beside a
         held frame of the previous track. Cosmetic; the dimmed held frame follow-up should cover it.
      5. Display power off, sleep or lock while a session is open: parking reasons compose by design; no live
         run has shown it. A session left open for hours also keeps the generation unfrozen (4A).
      6. Import, reset to defaults and profile switch reload the whole store: rebuild at close by the
         `STORE_RELOADED` sentinel. Stays a rebuild; it needs a test that says so.
      7. Actions with outside effects (cache clear, folder scan, account sign-in): never promised a Cancel;
         L2's session semantics must label them "applies immediately".
      8. Already boxed elsewhere: Studio from a session, preview theme activation, monitor change during a
         session, a target request during a session, `_on_settings_changed` on the parked generation.
    - Compaction (operator, 5 Dec): `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` is 27 for the lead and every agent; briefs
      stay short, structured and literal.
    - [x] Red on main, found by the L1 agent and confirmed by the lead 5 Dec: 27 failures in
      `tests/test_visualizer_logical_edges_parity.py` (the test-built owner lacks `_presentation_resolver`
      and `_sync`) and `tests/test_studio_chrome.py::test_settings_uses_the_same_backdrop_mapping` (its dialog
      double lacks `_opaque_body_underlay`). Triage agent `a4ce5284c52ab833d`, Sonnet, dispatched 5 Dec.
      Done, merged: both were tests behind intended changes (`685fd21fd`, `bba5a0b56`); the doubles carry
      what the real objects carry, no assertion changed. Both files green on main. Agent retired.
  - [x] Audit, operator 5 Dec ("double check that no settings that depended on the old constant rewrite settings
    are broken, I believe visualizer technical keys used to"): read-only, Opus Medium, agent `a9728251ffc96df32`.
    Normalisation or stripping done only at serialise time, keys that exist only because a full dump wrote them,
    listeners that relied on whole-root notices, cross-file derived values, and one technical-key edit traced
    end to end (edit, write, notice, running Visualizer and worker, restart, mode switch).
    Result, 5 Dec (read-only, each route run, not only read): nothing broken. A per-mode technical edit writes
    only the Visualizer file (the section and the Custom cache in one change set), notifies `widgets` and
    `visualizer_custom_presets`, reaches the activation payload the worker reads, survives a restart that writes
    nothing, and a mode switch picks the other mode's own profile. No global mirror of technical keys is left;
    normalisation runs on every widgets-root write and at load; absent keys are filled and written; retired
    globals are dropped on load from v2 and from a planted v3 file. Behaviour worth knowing, none new: two
    processes can pair a newer owner file with an older one (accepted in the contract); the old-geometry
    migration on a runtime mode switch commits two revisions. Not checked: two live processes, the frozen build,
    tools that read the files directly, every reader in `visualizer_presets.py`, callers of
    `set_spotify_visualizer_settings`. Opus Medium behaved well here: bounded, proved by running, no file touched.
    The measured half of L0 (round-trip costs, resource census, GC baseline) waits for displays. A harness that
    drives the real dialog without patching `exec` is L1's first deliverable, since none exists.
  - [ ] **Preserve all ownership/resource guarantees or improve them.** No R-49 hide-only half-stop,
    zombie QObject/GL/QRhi resource, unmanaged callback, leak, duplicate Visualizer/beat engine,
    orphaned provider/capture/COM subscriber, duplicated GUI owner, hidden timer or new Settings render
    engine. Keep strict lifecycle barriers, exact generation+manager identity, lazy capability admission,
    zero-work dormancy and documented close/release order. A disabled capability RETIRES; a temporary
    pause PARKS, with independently composing park reasons and fresh-frame/clock re-entry.
  - [ ] **Least-disruption hierarchy (hard contract):** (1) no interruption for read-only Settings and
    safe in-place edits; (2) stage and atomically apply a minimal affected-owner transaction with
    targeted release/re-admission; (3) only when an otherwise safe substantial visual change would
    jump, the existing compositor fades **OUT -> commits behind the fade -> validates the new
    authoritative frame -> fades IN** over the smallest affected region; (4) **last resort**
    complete engine-owned teardown/rebuild only for proven structural incompatibility, device/context
    failure or irrecoverable owner state, never as a shortcut. Process-global/backend changes may
    instead require an explicit application restart. No arbitrary "all Settings changes rebuild" rule.
  - [ ] **Profiles/desktop:** Screensaver RUN/CONFIG, Dashboard, Diagnostic and eventual SMP consume the
    SAME architecture, with their real input/security and source/visualizer policies. Windows
    **Winlogon/secure/unknown desktop retains EXACTLY the existing proved saver
    Settings request, exit and handoff behaviour**: do not invent either an
    automatic live Settings window or a blanket ban on a historically valid
    Settings action. No extra HWND, Studio/shield, browser/OAuth, new input
    capture or lock/login focus manipulation. Treat account/credential actions
    as fail-closed on noninteractive/unknown desktops; desktop identity and
    Settings-request authority are separate axes and need real Windows proof.
    Existing Screensaver and Dashboard runtime behaviour remains as-is until its specific gate passes.
  - [ ] **Settings conceal/restore for BOTH Studios (mandatory, not optional polish):**
    keep the existing QWidget Settings alive in the same SettingsSession but
    **visible only until the Studio presents its FIRST authoritative frame**;
    then fully CONCEAL Settings for the complete Visualizer Studio or
    Theme Studio session, with no interactive Settings controls, popups,
    taskbar minimization, duplicate Settings window or focus rivalry.
    Restore the SAME Settings QWidget afterward, preserving page/pill,
    scroll, selected mode/preset, Custom, undo and Settings session.
    Keep the proven beneath-Studio, non-activating reveal and Win32
    expose/WM_PAINT workaround; activate Settings only after the Studio
    disappears. No Settings flash between consecutive Studios/mode switch;
    handle early presentation failure, scene loss, close, Esc, Alt+F4,
    Save/Cancel, application shutdown and invalid wrappers. Replace the
    `QDialog.exec()`-dependent lifecycle with an explicitly owned async
    session; **asynchronous does NOT mean non-modal, nor leaving Settings
    visible next to Studio** (modality is per profile, 30 Nov). The session
    owns real Preview/Apply/Cancel through a revert journal of the changed
    keys' committed values, never a shadow settings model, and not a fake
    rollback via the 30-step SettingsUndo. No QML Settings rewrite.
  - [ ] **Proof/acceptance:** impact-map every existing settings key/side effect; no-change identity
    preservation, repeated Settings+Edit+Studio+source/mode/capability/monitor cycles, healthy
    graphics backend and first visible frame, performance p50/p90/p99, CPU/GPU/VRAM, native heap,
    Python/QObject/QML wrappers, subscriptions/timers/threads/COM, same-profile no-run controls,
    correct remote/mixed-DPI and secure-desktop negative controls. Existing failure probes R-49,
    R-53/56/59, R-175, R-22/U-09 and R-80 are essential. Use **synthetic test-owned settings**;
    never test against mutable operator-authored presets. **AUTOMATED GATES FIRST:**
    implement the detailed document's A1-A8 executable tests, covering
    no-change identity, real Studio conceal/restore/first-paint/focus order,
    precise resource retirement, dormancy, no leaks, first-authoritative
    frames, minimal fade and profile/desktop negative controls. Publish
    machine-readable evidence; a mock or screenshot without a real GUI
    execution is not a pass. **No routine operator checks or sign-offs**
    for measurable behaviour. Reserve human judgement for inherently
    subjective visuals or physical protected-desktop interactions that
    cannot safely be automated; leave that route unchanged if unproven
    while independently green interactive profiles proceed. Existing
    permission for agent-started heavy game load remains binding.
    Do not delete existing R-175 memory-attribution work just because
    unnecessary teardown is later reduced.
  - [ ] **SMP handoff stays deferred:** when SMP is separately admitted its M8 adds player-specific
    output-device, decoder/queue/library/SMTC live-setting transactions on this shared base;
    SMP playback/Media survive Settings and its Visualizer parks/resumes to zero active work.
    This common QoL milestone does not start SMP or remove its existing M8 proofs.

### 1B.9 Settings and Studio window corners bleed (continues 1.9)

- [ ] Studio's outer corners to match the visible Settings improvement: UI-1 of `Docs/Future_Work/Studio_Corners_Card_Rim_and_Visualizer_Rotate_2026-11-09.md` (its live checklist).
  Do it with this section's corner work, as one owner.

Measurements, rejected alternatives and the residue no layered window can remove:
`Docs/Architecture/Settings_Theme_Architecture.md` (native corners).

- [ ] Side defect: the Studio window shows only blur (no title bar or content) in native captures by
  `tools/settings_native_corners.py --window studio`; find whether it is the capture setup or the Studio.
- [ ] Side defect (red on main before this work): `tests/test_waveform_studio_theme.py::
  test_every_theme_yields_readable_studio_chrome[Matte Graphite [Single]]`, accent-text contrast 2.12 against 4.5.
- [ ] `tools/settings_native_corners.py --qt-scale-factor` sets Qt's `QT_SCALE_FACTOR` inside the tool process to
  emulate 100% and 200%: decide whether that tool-only use stands under the no-environment-variables rule.
- [ ] Window border material: the border ring takes 1.7b's border-material treatment (one rule for cards and
  windows), inside the +2 px budget (unused: the border stays 4 px).

### 1B.10 Presets (Opus Medium, low priority, when nothing more significant waits; the lead judges the pixels)

Every preset must read as unique and visually impressive; the agent may ask the lead for a feature or
architecture a better look needs, if it is not wasteful. Order: Spectrum, then Extruded Bubble, then Neon Lake;
the agent reports after each mode for the lead's pixel review. Presets are authored, mutable and exchangeable:
this item describes looks, and nothing here or anywhere names, counts or pins them.

The operator's taste for Spectrum (11 Nov, on five of round 1: "are all ghastly ugly"): wide glossy, chrome,
capsule, grid-on-block and dark-fill looks fail; fine luminous gradients pass; fewer good presets beat a full slot
count. The Spectrum features and the Bar Gap control are in `Docs/Reference/Visualizer_Reference.md`.

Every 3D look (operator, 14 Nov): never a near-lens blob (a defocused shell or bubble in front of the camera);
the lead rejects any still or showcase frame that shows one.

- [ ] Defect: growing a painted Neon Lake grid shifts the picture 0.055-0.11 of a level on average (allowance
  0.02); `tests/test_neon_terrain_growth.py` holds it as an expected failure. Cause not found (tile alignment,
  edge clipping and mound position ruled out). Root-cause it, with the far-land Water trench below if related.
- [ ] Defect: a river painted with the Water brush in Neon Lake's far land draws as a straight-walled trench, not
  along its path (reproduction: `render_neon_evidence.py stills --preset 1 --look
  .artifacts/evidence/visualizers/shockwave_grid/presets/20261114_round1/side_defect_far_water_trench/look_river.json`).
- [ ] Side defect: Rim Glow measures distance to the square edge (`spectrum.frag:783-785`), so it facets at
  rounded tops.

### 1B.10a Extruded Bubble stream and particle response (after the native port)

- [ ] **Investigate the remaining weak speed swing after N5.6** (operator, 23 Nov). Isolate the visible
  population first. Compare the global stream and shell transport with bead chains, wake fizz, snow
  and ambient specks on the same recorded passage. Measure each active layer's velocity through quiet and
  loud input against its own transport owner, then repair the layer that misses the intended swing.
  - [Log bundle](logs/evidence_chest/logs8acd9d88e9.zip) records the 22:46 Studio edits and preset save.
    Its Studio and timing logs establish the control path. The visible layer and achieved velocity remain
    unmeasured. [R-251](Docs/Historical_Bugs/R-251_Extruded_Bubble_Stream_Speed_Range_Was_Attenuated.md) covers
    the narrower global-stream endpoint repair.
- [ ] **Finish the Studio motion controls after N5.6.**
  - [ ] Replace Studio's separate Stream Speed (Quiet) and Stream Speed (Peak) controls with one range
    slider on the existing range setting. Keep authored values, with no endpoint pinning.
  - [ ] Add the Motion section for Stream Speed, Drift and, if it belongs there, Path through the
    existing settings spec owner.
  - [ ] Add separate Particle Reactivity and Microbubble Reactivity range sliders to Motion, with
    quiet-to-loud endpoints for each layer. Bind them to the existing settings spec and each
    layer's transport owner. These controls are a separate post-port deliverable from the
    speed-swing investigation.
- [~] Themed list scrollbars: a real Windows 11 hover check in 1B.14's Settings and Studio box (every Settings
  tab's scroll area takes the same owner). The Studio's QML bars are 1B.14's.

### 1B.12 Fullscreen glyphs relative to the Visualizer's display (contract: plan 01 M3c)

- [ ] A display arrangement changing while the saver runs is covered only by re-admission in tests; check it on
  the topology-replacement path.
- [ ] The Reset Camera glyph (a font character) shows coloured edge fringes in off-screen crops; confirm on a
  real display and paint it as a path like the arrows if it does there too.

### 1B.13 Hold right-click to pan the live Visualizer (contract: Spec.md / Contracts.md input)

- [~] Native pointer capture on a real foreground window (tests use a stand-in capture): 1B.14's held-right pan
  box.

### 1B.14 Lead verification runs (operator, 11 Nov: "why can you not make tests that exercise these?")

Tools: `--only-display <index>` (RUN only, fails closed) and `tools/d1_run.py` (the real saver on one display,
bounded, frames read back from the saver's own window and from the desktop, crops, logs; refuses the primary
display; `--help` holds the recipes); both in `Docs/Reference/Harness_Index.md`. Permissions (operator, 11 Nov):
bounded runs on Display 1 are the lead's; Display 0 is rare (the lead only, through `--allow-primary`, never in a test, recipe or automated run; agents never take it); builds run only through GitHub's workflows.
Agents build harnesses and prove them hidden; each visible run is short, bounded, fails closed and tears down.
Every `[~]` box in this plan that says "D1 run", "Studio run on D1" or "Frozen run" is run in these sessions.

- [~] Cursor after exit (R-183) on D1 with `tools/cursor_exit_observer.py`: key, click, mouse-move, link click
  (browser launch stubbed), Settings and Dashboard exits, the pointer placed over the saver on D1 for the
  run and put back after; a verdict per path. Then R-183 is accepted, or the failing path is fixed at the
  retire owner and re-run.
- [~] Held-right pan on D1: real pointer capture on a foreground window (press, drag, release; a click still
  opens the menu on release; focus loss mid-pan releases the capture).
- [~] Expanded Visualizer on D1: expand, collapse, the fullscreen arrows offered for the real arrangement, the
  move toward D1 from a hidden D0-side owner where that can be driven without showing anything on D0; frames
  grabbed and reviewed by the lead. What truly needs both displays visible is listed in the report, not assumed.
- [~] Settings and Studio windows on D1: corner drag and resize from each corner by messages (the alpha-1 corner
  pixels keep input); the Studio's corners captured natively; the scrollbars of the theme list, the theme
  filter's popup, the Sources list and autocomplete captured (theme them through `shared_styles` if they are
  native bars there; 1B.11, 1C.9).
- [ ] Frozen build: `tools/github_remote_build.py` on the pushed commit (the lead's standing permission).
  - [ ] From the artifact: the engine worker's import closure is QtCore only and the image worker's Qt
    dependencies are the expected ones (the oracle of `tests/test_visualizer_engine_import_weight.py`, run
    against the frozen manifest); icons unchanged.
  - [ ] The frozen product on D1 with diagnostic flags: worker memory flat across a Settings round trip; the
    first Neon Lake activation logs a cold link or a cache hit and never an activation-failure reload; the
    second run a cache hit.
  - [ ] In the same frozen run: saves work, and a Studio opens (the 6 Nov "QtQuick.Controls.Basic is not
    installed" fix; contract `Spec.md`, frozen QML package contract;
    `test_every_shipped_qml_import_survives_the_frozen_prune`).
- [ ] Real audio endpoints: a test that opens real WASAPI loopback in the engine worker and drives the product's
  own device-change path with real endpoint ids; it skips cleanly with a stated reason where the machine has no
  second endpoint.
  - [ ] Two or more active render endpoints: a default-device change to the other endpoint (the notification
    delivered with its real id; no system setting changed) and capture resuming on it.
  - [ ] One endpoint: invalidate and reopen on the same endpoint.
  - [ ] Endpoint removal by its notification.
  - [ ] The in-process path too.
- [ ] First reveal, worker against in process, without load on D1: the time from activation to the first drawn
  frame for each mode on both paths.
- [ ] `tools/d1_run.py` hands `screen.grabWindow(0)`, a `QPixmap`, to its writer thread (`_write_frame`; 12 Nov night
  audit, low 1). It works only because Windows' platform reports threaded pixmaps: convert with `.toImage()` on the
  GUI thread (one frame's copy) so the tool does not depend on it.
- [~] Carried from section 1A's former "Awaiting Validation" list, in the D1 sessions: the changed glyphs as
  zoomed crops; camera and child placement round trips; long fullscreen metadata and controls; material
  comparisons on native pixels.

### 1B.16 Tooling (Docs/Reference/Tooling.md)

- [x] Retired 5 Dec (lead; the box was the lead's to judge, as before the Codex slice reworded it):
  `verify_compile.py` (repo root; compiled three hard-coded UI files, no caller, `python -m py_compile` and the
  suite cover it) and `.github/tools/linux_smoke_dist.py` (a wrapper no workflow calls; `tools/linux_smoke_dist.py`
  is the live one). Caller evidence: `Docs/Audits/Workflow_Pins_And_Dead_Tools_2026-12-05.md`. Both stay in git
  history. The medium and low Tooling.md rows stay unless a caller check proves them dead.
- [x] Workflow actions pinned by commit (Codex slice, merged 5 Dec; the lead re-resolved all four tags with
  `git ls-remote` and they match); the Vulkan-Headers line now says what is known.

### 1B.15 Housekeeping the lead decided (engineering choices, not operator decisions)

- [ ] Extruded Bubble evidence of 20 Oct: the references now point to
  `.artifacts/evidence/visualizers/extruded_bubble/20261020/` (`RELOCATED` in `tools/artifact_migration.py`),
  but neither that folder nor the old `Docs/Reference/Extruded_Bubble/Evidence/2026-10-20/` exists on disk any
  more: the media `Investigation.md` cites is gone. Say so in `Investigation.md` (one line under its evidence
  list) so nobody hunts for it; the 22 and 23 Oct folders are still referenced and still ignored by git.

## 1C. Operator's diagnostic run (11 Nov, evening; ahead of everything in 1B that is not already in flight)

Rule for this section and from now on (operator, 11 Nov: "do not rely on me for future runs"): the plan holds
every task in detail before it is dispatched;
an agent's brief is its plan item, and its report is checked against the boxes, never taken on trust or kept only
in the lead's memory. Each item below starts with a root-cause box: the cause is established on the real product
path (an off-screen reproduction or a Display 1 run), with a negative control, before anything is changed.

### 1C.2 Display moves retarget the live Visualizer (R-194)

Operator: "we do not want teardowns and rebuilds unless absolutely needed. They are a last resort." A display move
attaches the session to both scenes and commits in place (decision: plan 01 M3c; rule:
`Docs/Guardrails/Presentation_Change_Preflight.md`, "Retarget before rebuild"). Teardown remains only for a display
arrangement change, a display added or removed, the owning display lost, Settings, and corrupted-object recovery.

- [ ] The 1.5 s preparation bound on a cold shader cache (34 units land at 1.22-1.28 s warm, close to the bound).
- [ ] PyOpenGL's `GL_TIMEOUT_IGNORED` has the wrong value (`glWaitSync` rejects it): the move uses the GL spec's
  value; record it where GL constants are shared so nothing else takes PyOpenGL's.

### 1C.3 Fullscreen Now Playing: one Edit contract with the Media widget (R-189)

Contract: plan 01 M3c; evidence `.artifacts/evidence/visualizers/shared/expanded_now_playing/20261112_1c3_after/`.

- [ ] Side defect (watch): `tests/test_visualizers_fullscreen_mode_pill.py` crashed once with an access violation
  when run after overlay_settings, fullscreen_edit and overlays in one process (not reproduced with two files).

### 1C.4 Spline Curve's white lines show about one pixel into the card border (R-191, R-192)

- [ ] The tests that open windows were not run on the merge (`test_qtquick_visualizer_clip_smoke.py`, Neon Lake's
  `actual_neon_qsg_pixels`): run them hidden at the next milestone run.

### 1C.5 Volume child control: its drop shadow was cut off sharply (R-187)

- [ ] The agent could not reproduce the cut at the operator's stored Media layout (no volume edits in their
  settings): a D1 run with a copy of the operator's profile (1B.14), a 4x crop of the volume bar, lead review.

### 1C.8 Neon Lake: the water's edge and face lines can be hidden completely

Contract and evidence: `Docs/Reference/Neon_Lake_Basin.md` "Water Lines".

- [ ] Re-render the showcase WebP at Water Lines 0 with `tools/release_media.py` (Preset 3 at 0 on the heavy
  recording) and review it.

### 1C.10 Neon Lake round 3 (operator, 11 Nov evening; one Opus High agent when a slot is free, in this order)

One agent, one mode (`shockwave_grid`), four features and two repairs, each its own reviewed checkpoint. Every
new control is a canonical spec entry in `core/settings/visualizer_mode_settings.py`, off or neutral by default,
authored neutral into every Neon Lake preset by the repair fill, shown in Settings and the Studio through the
spec, identical pixels and zero cost when off (a skipped branch, not a multiply by zero), Settings/Studio and
engine-worker parity rerun, `Docs/Reference/Neon_Lake_Basin.md` and the Visualizer Reference updated. Everything
ramps and fades; nothing pins at its ceiling on loud music and nothing mutes mid-song kicks in continuous play
(judge on whole songs with `tools/visualizer_replay/neon_lake_music_response.py --continuous`).

**a. Repairs first (they change what the rest is measured against)**

- [ ] 1B.5's dormancy fault: an ungrown grid with React To Music off pays for the terrain-overlay path; skip it
  (identical pixels, the pre-1B.5 cost), re-measured alternated in one session; the five unattributed GL calls.
- [ ] 1B.6's paused Studio preview: a paused seek shows the reaction the fixture has at that time.

**b. Water lines can be hidden: only 1C.8's box remains.**

**c. Spire glow on hits (operator: "spires should glow an editible colour on hits. Completely optional in the
Studio. If you want a test colour just pick one of the dominant colours.")**

- [ ] The hit part of the Growth drive exposed on its own (today it is mixed into the drive): a frame-field
  value and one uniform, memoryless on the fixed scale like the other drives; nothing per frame when off.
- [ ] Growth's share of a vertex's height passed to the fragment shader; emission added into the bloom target
  in proportion to that share and the hit value, so only what grew glows, tallest most; mounds glow less than
  spires by the same rule (Growth Shape decides), no separate switch.
- [ ] Two spec controls in the Studio's Reaction workspace beside Growth: "Spire Glow" (amount, 0 = off and
  identical to today) and "Spire Glow Colour" (an editable colour). No test colour is shipped in presets: the
  presets are authored at 0; for evidence use each preset's dominant accent (Preset 1 its magenta ridge colour,
  Preset 3 its gold).
- [ ] The glow rises with the hit and decays over a few hundred milliseconds (a ramp, never a flash that
  strobes); on sustained loud passages it settles below its ceiling so the next hit still reads.
- [ ] Evidence: a staged sheet (hit value 0, 0.5, 1 on Presets 1 and 3), one driven WebP on `heavy1`, the
  music-response trace with the glow term beside the song's envelope; lead pixel review.

**d. Vertex trace (operator: "would a vertex trace reaction also be viable? When on and a colour is chosen
vertexes react to music by changing colour to the chosen colour and you could select 'Random', 'Left to Right',
'Back To Front', 'Front To Back' and 'Center Out' as their starting points. Their speed and colour deepness
effected by intensity, making sure not to pin.")** Viable and cheap: the land's vertex points are already drawn
by a vertex shader that knows each point's position, and the mode already carries a small ring of travelling
wave fronts from the tick to the shader.

- [ ] Design note first (half a page in `Neon_Lake_Basin.md`, seen by the lead before code): each vertex gets an
  order key in 0..1 from its position by the chosen start: Left To Right (basin x), Back To Front and Front To
  Back (depth from the saved camera's forward axis, so it reads the same from the default view), Center Out
  (distance from the lake's centre), Random (a stable hash of the cell, so it never shimmers frame to frame). A
  trace is a front that travels along the key; a vertex's colour moves toward the chosen colour as the front
  passes and relaxes back behind it over a set tail length.
- [ ] Fronts are launched by the music in the tick (a hit above the passage's own level launches one), kept in
  a small fixed ring (as the wave ring is), advanced on the logical tick, sent as one uniform array; the vertex
  shader does a few operations per vertex per live front and nothing when the ring is empty.
- [ ] Intensity drives two things, both through soft knees so neither pins: the front's speed (faster on
  louder passages, bounded so a front is always seen to travel) and the colour's depth (how far a vertex moves
  toward the chosen colour; never fully replacing the land's own colour unless the control asks for it).
- [ ] Spec controls in the Reaction workspace: "Vertex Trace" (amount, 0 = off), "Trace Colour" (editable),
  "Trace Start" (Random, Left To Right, Back To Front, Front To Back, Center Out; Title Case as written here),
  "Trace Length" (the tail). Whether land vertices only or the water's vertices too: the agent renders both
  and the lead picks.
- [ ] It composes with Growth, Indents and Spire Glow without double-brightening (the trace recolours the
  vertex; glow adds emission; together they stay under the bloom ceiling on `heavy1`).
- [ ] Evidence: one WebP per Trace Start on Preset 1 with a test colour from its dominant accents, the
  music-response trace showing launches against the song, a continuous-play run over three songs (launch
  counts per third, no starvation after loud passages), cost per frame against the overhead baseline; lead
  pixel review.

**e. Islands (operator: "land can grow out of water but only in exceptional music circumstances"; optional,
last because it touches the water's edge)**

- [ ] The standing rule changes for this one feature only, and the docs say so: the authored shoreline never
  moves; islands are extra land that may rise inside the lake while the feature is on.
- [ ] "Exceptional" defined on the music's own scale and proved on whole songs: an island rises only when the
  passage level has stayed in the top few percent of the session's own recent loudness for some seconds *and*
  a strong hit lands; a cooldown follows; a quiet or even song raises none. Calibrate by presence on the
  recorded songs (0 on `quiet_intro` until its loud end; 1 to 3 across `heavy1`), never by absolute levels.
- [ ] A few fixed island sites per preset (seeded from the terrain record, in open water away from the shore and
  the celestial reflection path), each a smooth mound; an island rises over seconds and sinks over seconds
  (fade, never vanish), and never breaches the camera floor's clearance.
- [ ] The island gets a real water's edge without recomputing the precomputed bank distance: its shoreline
  distance is analytic (distance to the island's current waterline circle), and the shore glow, wet fringe,
  wave taper and reflections read the smaller of the bank distance and the island distance. With no island up
  the term is skipped and the frame is identical to today.
- [ ] The camera floor's ripple allowance and the water reaction account for an island that is up; Growth,
  Indents, Spire Glow and Vertex Trace treat island land as land.
- [ ] One spec control, "Islands" (off by default), with at most one more for how rare; in the Studio the
  Peak fixture can force one for authoring.
- [ ] Evidence: rise and sink WebP on Presets 1 and 3 with 4x crops of the island's waterline (glow and fringe
  wrap it, no hard ring), the whole-song launch table, GPU cost with an island up and with none, alternated in
  one session; lead pixel review. If the analytic edge cannot be made to look right, stop and report with the
  renders rather than shipping rocks without a shoreline.

### 1C.9 Sources: RSS Pools shows which pools are active and valid

Contract: `Docs/Architecture/Settings_Theme_Architecture.md` (the shared list style and the Sources pool rows).

- [ ] The marks seen with real stored health once (a D1 or frozen run of 1B.14 after a real fetch), lead review.
- [ ] Not rendered: a Mica theme; the onboarding lists keep their own style (decide whether they join the shared
  one when onboarding is next touched).
- [~] The Sources list's scrollbars (unthemed black native bars in off-screen renders; the Themes list too): 1B.14's
  Settings and Studio box.

## 1D. Operator requests (12 Nov, evening; after the current agents pass audit)

### 1D.13 Side defects found at its merge (15 Nov; Opus Medium when a slot is free of native work)

- [ ] Two tests fail only inside one long same-process pytest run (2,413 tests over 14 minutes), and pass alone:
  `tests/test_waveform_pulse_rim.py::test_pulse_rim_off_is_pixel_identical_to_the_light_pass_without_it` and
  `tests/test_qtquick_ordinary_widget_host.py::test_refresh_transition_clock_coalesces_arbitrary_simultaneous_consumers`.
  A third, `tests/test_qtquick_startup_reveal.py::test_startup_reveal_primes_zero_then_completes_at_one_once`,
  failed the same way in the 1D.12 merge run (4,407 tests over 33 minutes). Find the leaked state or ordering they depend on, and make each test own its preconditions.
  A one-process run of 4,529 tests (44 minutes) showed twelve more of this kind; they pass alone.
- [ ] Watch for recurrence of the Oscilloscope reflow clip-smoke red; retain captures and owner-resolved vertical
  geometry before judging the thresholded lit-row oracle. Protected QSG/clip implementation stays unchanged.
- [ ] Lead, Display 1: confirm R-221 in the product, Fullscreen Hide Borders with pixel shift stepping, and check
  whether the operator's lavender edge colour came from the shift.
- [ ] Checkpoint audit 1 M1 (1D.12 C): a display move back to a
  display whose Visualizer shell already exists replays the 3D control hint. The transfer reuses the retained root
  (`scene_controller.py` `transfer_visualizer_to`, `_adopt_visualizer_transfer`), and neither the host binding's
  `transfer` nor `_transfer_quick_visualizer_unit` re-projects `controlHintShown`
  (`_configure_quick_visualizer_input_admission` runs at bind and mode edges only). Case: A's hint on D1, move to D2,
  switch to B, hover on D2 (B joins the set), move back: D1's retained root still reads B as not shown and plays it
  again. Fix at the transfer edge (the adopting scene projects the session set); test with two hidden production hosts
  and the real `transfer_visualizer_to` (the defect reads as "display 1 root reused = True controlHintShown =
  False"), negative control today's code.
  - [ ] Its L2: `tests/test_visualizer_control_hint_once_per_mode.py::test_display_manager_hands_every_display_the_sessions_one_set`
    compiles `_configure_quick_visualizer_input_admission` out of `display_manager.py` and drives `SimpleNamespace`
    stubs; rebuild it on `tests/_display_manager_doubles.py`, and replace the `_admit()` stand-in for a display move
    (the test says a move rebuilds the root; it does not).

### 1D.10 Audit of 13 Nov: what is left after its merge (14 Nov)

- [ ] C++, with the next native build round: excuse `vulkan_context.cpp:205-207`'s two messages only when Qt6Gui
  is the caller; prune `surfaces.cpp`'s window registry (`:51-54`, `:295-305`). Then the lead runs host_check, which
  also proves the new `front_face_fixed_cw` control and the Qt-only cycle verdict on the GPU.
- [ ] Archive Foundry's close joins a read-only worker for up to 10 s on the GUI thread (audit low 5). Bound the join tighter,
  or detach the result safely.

### 1D.9 Linux credential encryption, port from the archived branch (Opus Medium, low priority; Linux is best effort)

- SECOND ROUND, 5 Dec. Codex delivered `origin/experimental/linux-credential-audit-fixes` (`025682d4f`), which
  claims the six fixes below and now also changes code Windows runs (the IMAP save moved to an I/O worker).
  NOT MERGED. Opus 5.5 Medium audit (agent `a8776ddd01d5855c3`, read-only, 135k tokens, 5 min; behaviour: ran
  nothing, checked the code not the branch's own document, said what it could not trace, e.g. secretstorage's
  source and that the Linux-fixture tests skip in this venv). Result: Windows DPAPI bytes, prefixes, legacy
  reads and downgrade are unchanged; Linux-only packages are imported lazily. Operator, 5 Dec: "see what you
  want to do and clean up after it if needed". Lead's ruling: finish it in house (agent `a698efc3b88d8d662`,
  Sonnet, own worktree, starts from Codex's branch), then the lead reads the delta and merges:
  - [ ] 1. MUST: a Linux legacy `plain::` IMAP file is deleted on any migration failure, including a locked
    keyring or a busy lock. Never delete for unavailability; replace only by a verified encrypted write.
  - [ ] 2. A cancel after the worker wrote leaves disk and the running backend disagreeing.
  - [ ] 3. Settings Save stays disabled with a stale status after a cancelled or refused request.
  - [ ] 4. Non-blocking locks make ordinary concurrency read as "credentials unavailable": bounded waits.
  - [ ] 5. A failed rollback deletes the replacement and leaves no credential (Windows too): temp sibling and
    replace at the commit point.
  - [ ] 6. OURS, pre-existing: a `plain::` OAuth token reaches `pickle.loads` on Windows. Lead's ruling (the
    earlier question to the operator is withdrawn): refuse a `plain::` OAuth token on every platform, file left
    untouched; OAuth is dormant, so nobody loses a working sign-in.
  - [ ] 7. Hollow tests and the missing Windows cases the audit named.
  - Unproven whatever happens here: a real Linux keyring. Native Linux acceptance stays best effort.
  - Cleanup (operator, 5 Dec: "Don't leave codexes branches if you've gotten what you need"): the four merged
    or superseded Codex branches, their local branches and their worktrees under `.codex\worktrees` were
    removed 5 Dec (two junctions unlinked first, targets intact). `experimental/linux-credential-audit-fixes`
    and its worktree go the moment the in-house branch built on it is merged.

- Codex delivered `origin/experimental/linux-secret-service-port` (`844387e5e`, 5 Dec). NOT MERGED. Opus 5.5 Medium
  audit (agent `afcff8d4c68d99215`, read-only, 136k tokens, 4 min; behaviour: read only, ran nothing, marked proved
  and suspected, said what it did not cover, e.g. the keyring library's source is not installed here): Windows is
  byte for byte unchanged; Linux needs fixes first. Verdict: merge after named fixes. Sent back to Codex through the
  operator (it holds the branch's context):
  - [ ] 1. An existing Linux `plain::` IMAP file is refused on read and then left on disk in cleartext for good.
    Re-encrypt it once the keyring works, else delete it (breaks `Persisted_Input_Compatibility.md` as it stands).
  - [ ] 2. The 32 key bytes are stored as `text/plain`; a backend that decodes text corrupts them, the read-back
    check fails, the item is never deleted and storage fails closed for good. Store base64 (or octet-stream) and
    delete the item when the read-back fails.
  - [ ] 3. Keyring calls unlock interactively with no timeout, under the module lock: the IMAP save runs on the GUI
    thread (`ui/onboarding/setup_page.py`, `ui/tabs/widgets_tab_gmail.py`), saver workers can raise unlock prompts
    while fullscreen, `get_storage_status` does a bus round trip on the GUI thread. Reads never unlock (locked is
    unavailable), the IMAP save moves to the I/O worker, bus calls get a timeout.
  - [ ] 4. `tests/test_steam_credentials.py` roundtrip and disconnect now fail on Linux (fake `dpapi::` encryptor).
  - [ ] 5. One constant as authenticated data for every file: blobs can be swapped between files. Bind the purpose.
  - [ ] 6. Tests the audit found hollow: the never-creates-a-collection test passes on an AttributeError; "locked"
    and "cancelled" are the same setup; nothing covers a Linux `plain::` IMAP file or Windows refusing `sskey::`.
- [ ] OURS, Windows, pre-existing (audit finding, not from the port): a legacy `plain::` Gmail token file is passed
  to `pickle.loads` (`core/gmail/gmail_bootstrap.py`), so any process running as the user can plant a file that runs
  code in the saver at Gmail bootstrap. Stop unpickling stored tokens (JSON, with a one-time read of the old DPAPI
  form) and refuse `plain::` on that path. Sonnet builds, Opus Medium audits.
- [ ] The Linux branch was deleted on 13 Nov and archived as tag `archive/linux-branch-2026-11-05`. Its one unported
  piece: Linux credentials through a per-user key in the Secret Service keyring (`core/secret_service_key.py`,
  the `core/windows/dpapi.py` rework, no plaintext fallback). Port it onto today's `dpapi.py` without changing
  Windows behaviour, with its tests and the `Linux_Plan.md` row updated.

### 1D.2 Fullscreen Visualizer display styles

- [ ] Watch R-192's enclosed axis. A monitor with no exterior edge on an axis whose extent is not whole at its
  DPR (the middle of three in a row; the centre of a 3 x 3 grid) keeps Qt Quick's stretch there, and Borders To
  Edge's frame shows it. `test_the_enclosed_axis_stretch_is_recorded_not_hidden` records it.

## 1A. Fullscreen, Rotate, material and corner items (1.0 to 1.9)

### 1.0 Rotate in ordinary and fullscreen Edit

- [~] Lead review of rendered frames (off-screen for ordinary Edit, D1 run of 1B.14 for fullscreen Edit): Rotate in
  every mode except Sphere, in ordinary and in fullscreen Edit.
- [~] Lead review of zoomed glyph crops: the rectangle/quarter-turn glyph against Reset Camera.

### 1.0b Studio Rotate control

Preview orientation is per-open state, separate from camera/artwork and desktop CUSTOM orientation; Copy Frame
captures it.

- [~] Studio run (D1, 1B.14 harness), lead review of grabbed frames: Studio's Rotate control in every mode except
  Sphere.
- [~] Same run: upright handle labels.
- [~] Same run, drags posted by messages: rotated brush/drag feel (the drag lands where the pointer is).

### 1.1 Mode switch with no direct cause (Awaiting Logs)

- [ ] No direct mode-switch cause in the supplied archive. On recurrence, correlate the reported time, prior/result
  mode, selected preset and runtime generation with the existing mode-transition owner and frame trace.
- [ ] Distinguish explicit selection, enabled-mode normalization and Settings restoration first.

### 1.4-1.5 Remaining fullscreen visual acceptance

- [~] Fullscreen run on D1 (1B.14 harness), lead review of grabbed frames: Media Bar and Floating Glyphs styles.
- [~] Same run: long metadata fitting.
- [~] Same run: multiline Edit boxes and optional album, including Save/Cancel.

### 1.6 Achievement Pulse child placement

- [~] D1 run (1B.14 harness) with `--geo`: check child placement after Settings/fullscreen return (replaying the
  saved payload on Edit entry must not change the canvas; disabled provider fields must not count as painted capsule
  rows).

### 1.7a Studio legibility follow-up

- [ ] Resolve the intended density once (the panel guard raises broad light surfaces nearly opaque to carry
  accent/focus marks).
- [ ] Minimally correct runtime semantic ink against its actual composed locations; retain authored/scene colours.
- [ ] Prove controls/traces on final off-screen wallpaper renders.

### 1.7 Material density (separate reversible slice)

Contracts and evidence: `Docs/Architecture/Card_Surface_Materials.md`,
`Docs/Architecture/Settings_Theme_Architecture.md`, `Docs/Reference/Visualizer_Studio.md`. Final native checks use both
operator wallpapers under `C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET`; Studio renders have no DWM proof.

- [~] Lead review of side-by-side renders (the supplied widget material screenshots beside current cards, both
  operator wallpapers): especially the good Glass/Frosted volume surfaces, Glass inset/distortion, and Studio
  panels/tabs/headers/wells.
- [~] D1 run (1B.14 harness), lead review of grabbed frames: exercise Settings Opacity Adjust and Widget Opacity
  Adjust in Style Overrides (-1..1, neutral 0).
- [~] Studio run on D1 (1B.14 harness): live Studio material switching, snap and resize, driven by messages.
- [ ] The remaining unsampled control/delegate inks.

### 1.7b Material-aware widget border (near-term, independent material slice; 10 Nov)

**Source implementation candidate (19 Nov, awaiting compiled shader and operator validation):**
The shared `OverlayCard`/`MaterialSurface` path now carries one separate material ring, a global
Border Surface choice (Normal / Theme / Acrylic / Glass / Frosted / Mica / Smoked), and an
independent Border Opacity slider (neutral 0). The ring uses the existing display backdrop,
adds no QML layer/extra capture, and never applies a border legibility panel. Do not mark the
feature complete on source checks alone: the committed `.qsb` is not regenerated by this
handoff and must be rebuilt with the pinned Windows Qt toolchain before runtime testing.
The following unchecked items are **mandatory acceptance gates**, not deleted work.

Contract: `Docs/Architecture/Card_Surface_Materials.md` §3.2.1.

- [ ] Extend the existing shared card `MaterialSurface` shader's rounded SDF to shade the **border ring** using the
  same display-local blurred backdrop already sampled by the fill; never create a second capture/blur, extra
  material pass, timer or per-frame Python owner.
- [ ] A material-enabled card inherits its surface material for the border **by default**. In
  `Widgets -> General -> Style Overrides` add **Border Material:** Inherit Surface (default) / Flat / Acrylic /
  Glass / Frosted / Mica / Smoked (explicit overrides). An explicit different border material still samples the same
  shared backdrop and draws through the same card shader (ring-local parameters only; no independent material item).
- [ ] Add **Border Opacity Adjust** (-1..+1, persisted neutral 0), following the existing
  `core/settings/surface_opacity.py` adjustment semantics and save/flush path. Zero is exactly the authored
  material/theme baseline, not an always-on override; nonzero adjusts border density independently of `Widget
  Opacity Adjust` and the existing family border-opacity controls.
- [ ] **No fixed minimum border-width rule (operator, 19 Nov):** admit material borders at every positive authored
  visible stroke width, including 1–2 logical px. Use proper continuous rounded-SDF coverage and device-pixel AA,
  not a 3 px eligibility gate that silently switches thin borders to Flat. At subpixel physical widths preserve
  sensible coverage and shape without inventing a thicker border. Verify 1/1.5/2/3/5 px at 100/125/150/200% DPR,
  with normal/material switching and all corner radii; let measured appearance decide future tuning.
- [ ] Retain the authored theme border colour/contrast as the ring's tint/edge authority and border width/radius as
  its geometric authority.
- [ ] On Normal or Flat, retain today's Rectangle border **pixel-identically**; on active material, remove overdraw
  by that Rectangle only for the ring.
- [ ] Must remain clear against the fill, including on Glass and bright wallpapers; validate stroke AA, translucent
  corners, 100/150/200% DPR, normal/material switching, card opacity/theme inheritance and Style Overrides reset.
- [ ] **Measure incremental material-border overhead, not accepted card-material cost (operator, 19 Nov):** take a
  comparable GPU/CPU/frame-time baseline with the *existing, accepted card materials* active, then enable the border
  ring alone. Compare one, several, and densely populated simultaneously visible ordinary widgets, plus existing
  material children/headers, over static wallpaper and during wallpaper transitions; include glass/acrylic/frosted/
  mica/smoked, normal/flat fallbacks, varied border widths and mixed DPR. Record GPU pass/sample counts where available,
  per-frame GPU cost, frame p90/p99, 90 Hz cadence impact, scene-graph item/node counts, memory changes and idle/dormant
  behaviour. The extra border must be in the SAME material shader/sampler invocation with no duplicate backdrop blur,
  capture, full-scene pass or per-border worker. Reject or optimise only a measured regression; do not re-open the
  already accepted card-material rendering or divert the native core work for cosmetic materials.
- [ ] Include the framed and expanded Visualizer frame using its own authored width, radius and colour, not the
  ordinary `OverlayCard` geometry. **Separate foreground path awaiting measurement (19 Nov):** the live Visualizer
  paints above its existing card-face shader, so the border-only material shader has to paint above those pixels;
  it cannot share the ordinary card's single face/border quad without covering the live content. Check 4K/90 Hz
  GPU/CPU frame-time impact of this *extra border-only draw*, static backdrop sampling, 1–2 px strokes and
  Native/Vulkan/OpenGL parity. Normal/zero-width/missing-backdrop must not instantiate a border shader, and no
  extra backdrop capture or work per frame beyond the existing conditional draw is permitted. If its measured cost
  is unacceptable, optimise/defer that Visualizer-specific material path, never the already accepted card surfaces.
  Material children/Context Menu keep their independent border semantics.
- [ ] **One-time cumulative material/UI/Steam audit (19 Nov):** (its document is no longer on disk: confirm whether the audit ran before doing it again) use `Docs/Temporary_Material_Surface_Audit_2026-11-19.md` to audit the full handoff, run its focused and Qt/performance tests, fix confirmed issues in their existing owners, record outcomes, then delete the temporary document and remove this checklist line. Do not advance native-core scope for the audit.
- [ ] Preserve older themes and settings via neutral defaults.
- [ ] **Shader bake and binary admission (BLOCKING):** use the project's pinned `PySide6` toolchain to regenerate
  `surface_material.frag.qsb` from its changed GLSL source for the full shipped QRhi target matrix, and run
  `tools/regen_qrc.py --shaders --check`; test the generated pack on Windows Vulkan and OpenGL before shipping.
  Source-only shader changes paired with stale compiled `.qsb` files must not be treated as a working material-border release.
- [ ] **Disabled/compatibility proof:** Normal border and zero-width border must keep pixel-identical legacy
  outlines on both Normal and material card fills. Test Theme inheritance, explicit override while the parent
  card is Normal, older saved settings, switch on/off, opacity reset, backdrop first-frame fallback, missing
  backdrop and hot-switch failure modes; verify no leaks/scene-graph churn after multiple Settings edits.
- [ ] **Shader and visual proof:** confirm ring/face order and rounded-corner coverage at 1, 1.5, 2, 3 and 5 px
  across DPR 100/125/150/200%, Glass/Acrylic/Frosted/Mica/Smoked, light/dark themes, bright/dark wallpapers,
  shared-backdrop updates and transitions, multiple displays and scale-aware CUSTOM layouts. Confirm the border
  never inherits the card's legibility guard, and no flat outline overpaints active material borders.
- [ ] **Incremental cost and dormancy proof:** benchmark *border OFF vs border ON* with accepted card materials
  unchanged, single and crowded ordinary widgets, overlapping material headers/controls, and on both Vulkan and
  OpenGL where available. Capture per-pass GPU median/p90, frame p90/p99, 90 Hz missed cadence, CPU, resource and
  material node counts, GPU-memory delta and shared-backdrop dormancy. Regressions must be measured and resolved
  before marking complete; this cosmetic task must not displace native-core priorities.

### 1.8 Gmail and Reddit/Reddit2 column gestures

- [~] D1 run (1B.14 harness), gestures posted by messages: top grips reorder.
- [~] Same run: solid-span endpoints change start/width and truncation.

### 1.9 Settings native corner clipping (next step is 1B.9: the operator's +2 px border allowance)

Reproducer: `tools/settings_native_corners.py`; evidence and the rejected candidates (Qt and post-Accent regions, an
inset native-child blur): `Docs/Architecture/Settings_Theme_Architecture.md`. No candidate code ships.

- [ ] Find a composition treatment that actually clips Accent material at the rounded silhouette: a viable rounded
  composition host, with input, resize/DPI, activation and lifetime proof (material transparency alone cannot
  close it).
  - [ ] First candidate, if the operator still sees escape (from 1B.9): the Windows 11 DWM corner preference on a
    non-layered variant (Microsoft's guidance excludes layered windows and windows with a region from system
    rounding; cost check: shadow ownership, translucency, the layered-window repaint path of section 9's freeze
    fix), then a composition-host clip. Whichever clips needs input, resize, snap and maximise, DPI change,
    activation and Studio-over-Settings modality proven on the real `SettingsDialog` and Studio window.
- [ ] Keep it a separate reversible fix.
- [ ] Repeat the four-case corner/border/shadow gate before claiming improvement.

## 2. Awaiting the operator (decisions only; details stay at the item)

One line each; the detail and evidence live in the section named. Nothing here holds a phase open, and nothing here
is an operator look: looks, listens and feels are the lead's proofs (1B.14), and what has no simple test is a
Watchlist entry (operator, 11 Nov).

- [~] **Framed aperture on the saver card (8 Nov, decision):** with R-181's absolute uniform-scale minimum, the saver
  card still lacks its 45° look: the 592x592 card holds a 1480x1480 world (0.4 px per world unit, aperture 5.29), still at the 90° x
  90° cap and visually the same as before (`.artifacts/evidence/architecture/framed_camera/20261108_scale_repair/`).
  45° on that card needs about 2.11 px per world unit (a 280-unit world). Decide: bound the framed aperture (or the
  vertical view) as well, or leave it to Edit (Restore Size, wheel up, side drag back to the wanted width).
- [~] **§1 8b P2:** decide whether to size the frame-age gain with a matched-GPU repeat game60 pair; gates 3/4 and their
  measurement limits are in the design record.
- [~] **Decision, Waveform Preset 4 (the reference):** sign off the fixed-scale v7 trade-offs against main and the
  "floor first" lift (`TROUGH_LIFT_MAX` 1.5 -> 3: Preset 4's ribbon rides about .7 higher at p90 and stops dipping
  into the floor, operator: "rather it goes a bit higher when it has to than clips"), or ask for the tag's exact
  Preset 4 dynamics (numbers at 7.1, "Fixed-scale rework v7").
- [~] **Decision, Waveform on a small 640x560 card:** Presets 5 and 6 cannot fit it either way: crests now graze the top
  on 14-47% of frames, against floor contact before (an authoring choice; no reaction was shrunk). Sign off, or ask
  for taller-body authoring.
- [~] **Decision, expanded card's hover Edit lane (plan 01 M3c):** the lane (Restore Widget Size, the transfer arrows)
  stays withdrawn on the display-wide card outside Edit, because each edits the ordinary card's layout, which
  that view does not draw (its Rotate glyph turns the expanded card outside Edit and saves at once). Return it,
  and what should each do while expanded?
- [~] **Decision, overlays on pause:** a pause does nothing to them (by the spec, not built): Now Playing is event-only
  and has already faded after its window; with Always Show it stays up by definition. Add a fade-out on pause?
- [~] **Decision, Audio Analysis group in the Spline Curve and Oscilloscope Studios (section 9):** keep it or hide it?
  Every offered control moves the frame (Spline Curve's; Oscilloscope's Flare and Drive, and Tone for Bar Count, Block
  Size and Input Gain), though the Oscilloscope's trace itself is the raw capture.
- [~] **Decision, Studio clip loops (section 9):** the clips now start and end mid-song at the chosen loop points (Human
  and Growing Pains on their groove) for a seamless wrap, not at the earlier quiet-to-hot windows. Keep the seam, or
  restore the quiet-to-hot arc?

## 3. Lead and agents: active, paused and queued work

**Agents and slots:** `Docs/Guides/Orchestrator_Handbook.md` section 1 is the one source (roster, models, audits). The
plan holds every task in detail before dispatch: a brief is its plan item, and a report is checked against the item's
boxes (operator, 11 Nov evening). Closing before opening (operator, 12 Nov): a slot takes no new work while its last
report is unreviewed or unmerged, and a dispatch is sized to finish inside a usage window. The native core's state and
tracks are in item 8b ("Order").

Live checklist: every open step is its own box; landed boxes are deleted at merge; keep `[~]`
validation steps and open side defects. Landed slices live in `Docs/Reference/Architecture_Checklist.md` (AC-01 to
AC-12, A-xx audit ids), `Docs/Audits/Settings_SSOT_Audit_2026-11-07.md` (AC-17 to AC-23), `Docs/Reference/Benchmarks.md`
("Recorded sessions") and the Historical Bugs records.

**Dispatch guard while the degraded-agent override is active:** decomposition is part of the brief, not left for the
implementer to infer. For a risky task, the lead records one owner/invariant set and one acceptance receipt per slice;
Opus 5.5 gets implementation-sized slices only. Sonnet can own or audit bounded source work. Haiku may be used as a
cheap independent **drift/receipt steward**: before a dispatch and again before merge it compares the planned slice
against this section's global order, active holds, changed-file boundary and named negative controls, and reports only
mismatches. It does not expand scope, invent missing requirements or certify a merge. This is intentionally lean:
existing focused tests and contracts remain the proof, not a new bureaucracy layer.

- [ ] **Learned levels still in other modes (lead audit, 7 Nov; operator: "Adaptivity is the enemy"):** move each to
  absolute audibility and fixed scales, mode by mode, with continuous-play evidence. The bus presence ratio
  (`musical_weight`, a 6 s running level) still gates:
  - [ ] Spline Curve (`devcurve_frame_runtime.py`); it also divides its body by a remembered peak
    (`devcurve_runtime.py`, 20 s memory, not opt-in), and its accents read a lane "above its own recent mean"
    (reactivity guide §13D, guide pass 8 Nov).
  - [ ] Extruded Bubble (`extruded_bubble_frame_runtime.py`).
  - [ ] Neon Lake (`logical_frame_capture.py`, `rendering/gl_programs/shockwave_grid_program.py`).
  - [ ] Oscilloscope.
  - [ ] Sphere.
  - [ ] `tools/labs/waveform_ribbon_recorded_input.py` still uses `musical_weight` and no longer matches production.
- [ ] **Vocal-band scorer into the music-response tool (8 Nov):** the PCM vocal-band (300-3400 Hz) series behind the
  mid-led routing evidence and guide §2C lives only in scratch (`lead_audit/vocal_band.py`); add it to
  `tools/visualizer_replay/waveform_music_response.py` as a lane so it survives scratch pruning.
- [ ] **Side findings of the Waveform second tick cut (7 Nov, not fixed there):**
  - [ ] `capture_visualizer_logical_frame` refreezes the common style (`freeze_render_fields(_common_style(widget))`,
    logical_frame_capture.py) on every tick of every mode, ~0.02-0.04 ms; a FrozenFieldsMemo would remove it.
  - [ ] The logical-tick capture reads every Waveform control (~150 getattr) and compares the whole configuration
    dict every tick (~0.07 ms together); a settings-change token would make the no-change tick free.
  - [~] overhead_baseline counted gl 182 / py 7010 per Waveform preview frame against the 81959727 baseline's
    180 / 6987: the lead confirms the two extra GL calls are accounted for, then deletes this box.
  - [ ] 11 of the 19 recordings in `logs/visualizer_recordings` lack native capture history, so the Waveform tick
    (PCM reanalysis) cannot replay them; identity proofs cover the other 8.
  - [ ] The Studio's step-state copy refuses NumPy dtype objects ("uncopyable Float64DType"); a dtype-keyed cache in
    a logical owner fails every Waveform Studio (`tests/test_waveform_studio_evaluator.py`; key by `dtype.str`).
    Add a line to the Studio's step-state contract.

**Active or paused:**

- [ ] Repair the shared Achievement Pulse mock field IDs (`build_mock_steam_view_model`): it emits rarity/session,
  while the card accepts total/latest/playtime/previous/source/selected. Existing fixtures can test impossible rows.
- [ ] Isolate active Widget Theme state between scene/display tests: the combined 33-file run fails four tests that
  pass alone (Achievement Pulse config, Gmail actions, Media projection and baseline theme material).
- [~] **D1 run (1B.14 harness), lead review of grabbed frames:** live Style Overrides/theme changes must reach
  Visualizer and Context Menu material in the current display generation (`_configure_quick_auxiliary`), including
  the new global opacity override.
- [ ] Extend actual faint-run pixel checks to light widget themes beyond the sampled Gmail/Media cards. Keep
  authoring-mirror failures separate from runtime material guards; contract:
  `Docs/Architecture/Card_Surface_Materials.md`.
- [ ] **AC-02 remainder:** what stays in `DisplayManager` until a second host needs it: the request and gesture
  routing that acts on the owner (mode/preset requests, view orbit, camera reset, Edit move/scale gestures,
  transfer glyphs) and the committed-CUSTOM profile resolver `_resolve_quick_visualizer_layout_profile`. Move any of
  these only when a second host needs them.
- [ ] **Settings round-trip memory growth (R-175; record `Docs/Historical_Bugs/R-175_*`):** the main cause is fixed;
  about 2.5-6 MB per round trip of unattributed native heap remains (against no-round-trip controls of the same
  build: Waveform +1.8 MB RSS a minute, Spectrum +0.3; round trips every 60 s still add ~2.5-4.5 MB RSS each on
  Waveform and ~3.5-6 on Spectrum; main ~19-20). Evidence:
  `.artifacts/evidence/memory/settings_roundtrip/20261107_settings_roundtrip/`.
  - [ ] Next: a heap-block histogram per reveal, or an offscreen render-control loop (the Studio saw 1-2 MB a
    session). The memory map puts the residual in the default native heap (+5-6 MB a round trip on both modes); it is
    not Python, retired wrappers, the Settings dialog (+0.1-0.25 MB each in isolation), the QML engine and its
    components, GL accounting, threads, handles or the driver's `private_other`. Left: the Quick window, its GL
    context and scene graph, and the Visualizer's GL programs per generation.
  - [ ] Gate 4 (8 Nov, 20 round trips, Spectrum P1): the same residual with the engine worker on and off (main
    +4.2 / +3.2 MB RSS, +7.0 / +6.1 MB private a trip); each trip also leaves ~1,700-1,800 tuples and as many
    weakrefs tracked (census, on and off), and the main process's pagefile-backed section views rose by 2 over the
    20 trips on both paths (106 -> 108 off). Attribute these.
  - [ ] The invisible Waveform live check grows with no round trips at all: +7.2 MB private a minute over a 600 s run
    (`wf_p4_no_roundtrip_fix`; ~3.8 MB a minute on the steady stretch between image steps; main
    `wf_p4_no_roundtrip_main`: +2.6 MB RSS a minute, branch +1.8). tracemalloc puts the Python share at ~1 MB a
    minute, mostly the harness's own per-frame lists (`tools/eb_live_phases.py` `_frames`, `_waveform_signals`,
    unbounded for the run) and the probe; the rest is native heap, unattributed. It bounds any round-trip slope from
    a 60 s schedule. Next: overnight, R-97 method.
  - [ ] The Spectrum P1 control (`sp_p1_no_roundtrip_fix`) kept RSS flat (+0.3 MB a minute) but private bytes jumped
    +476 MB at ~7 min, non-resident, and fell by 216 MB two minutes later: committed-not-touched memory, R-97/R-99
    territory.
  - [ ] One `QWidget` wrapper of every Settings dialog outlives it: the initial tab's placeholder
    (`ui/settings_dialog.py` `_build_tab_by_key`: `removeWidget` + `deleteLater`). Its C++ object is destroyed, no
    Python object refers to it, a full collection leaves it: shiboken keeps the wrapper. One small wrapper a trip.
  - [ ] The Settings dialog barrier's `destroyed` callbacks outlive it in the live run: tracemalloc shows 459
    `functools.partial` objects from `RuntimeDestructionBarrier.watch_qobject` (`engine/runtime_destruction.py:250`)
    added and kept every round trip (~36 KB; the dialog barrier watches 467 objects). Not reproduced with a bare
    dialog (298 watched, all released).
  - [ ] `QuickSceneFactory` is per display generation, not process-level as its docstring says, and its
    `QQmlComponent`s have no QObject parent: Python owns them, so they outlive their engine for as long as their
    wrappers do (until R-175's collection). Fix the docstring or the ownership.
- [ ] **GC freeze per generation: the live check is owed (lead, quiet machine).** Evidence:
  `.artifacts/evidence/memory/gc_gen2/20261107_gc_gen2/` (`live_roundtrip_wf_p4_{main,pregc}/`).
  - [ ] Waveform P4 and Bubble, 600 s, game60, with `--frame-trace`, alternating main and branch; then
    `tools/frame_trace_report.py` for gen1/gen2 pauses per hour and the heap census at the reveal.
  - [ ] One long run with a few Settings round trips (`tools/visualizer_live_check.py --settings-roundtrip AT[,AT]`):
    a re-freeze after each reveal, no barrier timeouts, flat memory, and the `[GC_POLICY]` lines.
  - [ ] The live 64-152 ms spikes at Waveform preset switches are not yet attributed; the live trace will show
    whether they are collections.
- [ ] **Lead, the quiet machine (evidence
  `.artifacts/evidence/performance/quiet_session/20261107_quiet_session/<task>/receipts.md`):** owed runs and the
  baselines they are judged against (overhead baseline `tools/baselines/overhead/2026-11-07_4bb2b775.json`):
  - [ ] M0 EB baseline (`2_m0_eb_baseline/`) gaps, never measured: GPU `TIME_ELAPSED` (the live check has none),
    p95/p99, lease/pool counts beyond the media leases, audio-to-photo freshness, and the unexplained two-monitor
    canonical game60 outlier (48.6 fps, never repeated). Reference: only the display-sized view moves; under game60
    its render mode is 8.2 ms against 4.4 at the card (over §0.7's 8 ms) and fps 64 against 73; tick (5.1 ms game60,
    2.7 idle) and GIL do not depend on size.

**Found while landing AC-01 (not yet admitted):**

- [ ] `tools/flicker_test.py`'s Widgets-tab `setup_ui_only_*` modes patch `widgets_tab_media.build_visualizers_ui`,
  which no longer exists anywhere (the Visualizer left the Widgets tab at V7), so those modes fail at `getattr`
  before measuring (its mode-body stub now targets `spec_mode_builder.build_mode_body`).
- [ ] Gate note: `tests/test_release_media.py::test_source_change_during_capture_discards_media` fails in any agent
  worktree (and in a fresh one on main) because the operator's Usu scene originals (`assets/usu/scenes/UsuScene*.png`)
  are untracked and exist only in the main checkout; environmental, not a product defect.

**Found while landing AC-03 (not yet admitted):**

- [ ] Production never calls `engine_lifecycle.cleanup`: the terminal path is `stop(exit_app=True)` and its barrier
  finalization (and the post-loop `finalize_after_event_loop` backstop); `cleanup()` is reached only by tests. AC-03
  retires the tier on both paths (idempotent); a change to one terminal path must check the other.

**Found while centralizing tool output (not yet admitted):**

- [ ] Dead evidence references (the folders no longer exist; `tools/artifact_migration.py refs` lists them):
  `logs/evidence_chest/08_*` in Historical_Bugs R-53/56/57/58/59/60/62, `.artifacts/evidence/{ribbon_path,
  ribbon_frames,ribbon_strip,expanded_visualizer,oscilloscope}` and several `waveform_ribbon/wr*` folders in
  `Docs/Reference/Ribbon_Path.md`, `Waveform_Ribbon_Lab_Plan.md` and
  `Waveform_Ribbon_Mist_Failure_and_Replacement.md`. Left unchanged; prune or mark historical on review.

**Side defects (Studio stall / clip selection):**

- [ ] Bubble, Sphere and Extruded Bubble replay a change in one GUI-thread evaluation (no frame budget). While
  playing, the pass restarts, so the replay is short. Paused, an edit 6 s into Human still costs one evaluation of
  about 1.5 s (Bubble), 0.3 s (Sphere) or 0.2 s (Extruded Bubble), measured 7 Nov without load. Give them the frame
  budget (`ExactReplay`) or accept the cost.
- [ ] A restart still replays the clip's 2 s analysis lead-in (`clip_loop.PREROLL_S`) under the 8 ms budget. That
  holds the preview for about 0.7 s (Waveform) or 1 s (DevCurve), shown as "Updating...". A larger budget for that
  one replay would shorten it.
- [ ] `tests/test_visualizer_control_hints.py::test_lazy_visualizer_root_retains_initial_hint_capability` still
  builds a `QuickDisplayWindow` (it is never shown), which the probe rule forbids. Move it to the render-control
  pattern.
- [ ] `tests/test_studio_exit_every_mode.py` still calls `shiboken6.delete(...)`. The plain-orbit file's two calls
  left Qt Quick's pointer state dangling, and the next Quick window's mouse event in the same process crashed (the
  control-hints access violation). Check whether this call is safe.

**Found while building Expanded Visualizer M2 (not yet admitted):**

- [ ] Extruded Bubble drift family revisions are process-global (`extruded_bubble_drift_log._REVISIONS`): two
  identical replays in one process publish different labels, so in-process digest comparisons of EB (and the
  Studio's packet-hash proofs, if they ever replay EB twice in one process) differ for no behavioural reason. The M2
  harness numbers each replay from 1 (`fresh_drift_revisions`). A per-runtime counter would remove the trap.
- [ ] A takeover fade completes on the publication edge only: like the activation fade it has no deadline, so with no
  logical publication (displays off, parked) an expand or collapse in flight waits and finishes when publications
  resume; the coordinator meanwhile refuses mode requests and transfers as busy. Watch for it at M5 (display power).
- [~] Lead review of a rendered expanded-card frame (hidden host, then D1 grab): the expanded card shows the theme's
  surface material (the Visualizer card's `visualizerCardSurfaceMaterial` exists since 0b4abe04, so it is no longer
  a plain rectangle).

**Found while building Expanded Visualizer M3 (not yet admitted):**

- [ ] An ordinary root's initial fade runs its family's own fade from QML's default: the host writes `fadeOpacity`
  before parenting (`OrdinaryWidgetPresentationHost._adopt_item`), but a family `Behavior on fadeOpacity` (the
  OSD's, 1150 ms) is already live, so the root animates 1 -> 0 instead of starting at 0, and a
  `set_fade_opacity(1.0)` in the same turn reads the not-yet-ticked 1.0 and is skipped
  (`RetainedOverlayWidget.set_fade_opacity` compares first), so that reveal is lost. Harmless today (the startup
  gate is closed while generations build, and a real OSD reveal arrives later), but a mid-generation root with an
  authored fade would show a brief fade-out. The M3 test waits it out. Fix at the host (project the initial fade
  with the Behavior bypassed) when admitted.
- [ ] The overhead baseline cannot see the QML scene: `tools/overhead_baseline.py` renders render nodes on a bare
  host, never `DisplayScene.qml`, so scene-level dormancy (M3's cover) is proven by the QObject census and the
  no-per-frame-work structure instead.

**Found while building Expanded Visualizer M3b (not yet admitted):**

- [ ] A Card on a material shows the wallpaper, not the Visualizer: the shared backdrop is the wallpaper layer only
  (`Docs/Architecture/Card_Surface_Materials.md` §3), so on Glass over an opaque mode (Extruded Bubble) the card is a
  blurred wallpaper the Visualizer hides everywhere else. It reads as a tinted panel (evidence still
  `extruded_bubble_06_card_glass.png`). Lead review on rendered stills (Glass over Extruded Bubble, then other
  modes): whether that is acceptable. (Surfaces over the Visualizer stay Normal: D7 point 7 was rejected, operator 29 Nov.)
- [ ] Right-hand corners sit further in than left ones: they keep clear of the card's hover-revealed controls (about
  80 px from the top edge for the collapse glyph, its tip and the 3D hint; the bottom for Reset Camera, the preset
  steps and their tip). Fullscreen Edit (M3c) can move an overlay. Lead review on rendered expanded-card frames:
  revisit if the gap reads odd.
- [ ] Now Playing needs an admitted Media card somewhere: it reads the Media model the Visualizer already binds; with
  Media off on every display there is no source and nothing shows (by design: no second Media source).
- [ ] The hidden render host never waits for the GPU: `tools/expanded_visualizer_evidence.HiddenDisplayHost.render`
  queues unthrottled frames, so the next texture upload (a glyph, a layer) waits for the whole queue (40-390 ms
  measured on the M3b scene) and time-based QML animations jump past what a test samples. The M3b tests finish each
  frame (`glFinish`); other users sampling animations should too, or the host could finish its frames itself.

**Found while building Expanded Visualizer M3c (not yet admitted):**

- [ ] `tests/test_visualizer_preset_glyphs.py` opens a real window (offscreen QPA hangs it), so the glyph-row agent
  could not run its updated assertion (Edit's glyphs match the card's 26 px). Port it to the hidden production host
  (QQuickRenderControl, as `tests/test_visualizer_glyph_row.py` does) and run it.
- [ ] `tests/test_qtquick_context_menu.py` fails after `tests/test_qtquick_custom_layout_owner.py` in one process
  (the 1B.1 side defect); the same pairing also turns three `tests/test_visualizer_direct_gestures.py` tests red
  (Alt-wheel / Alt-drag gestures never begin; reproduced without the M3c single-axis/rotate changes), so it is the
  same leak.
- [ ] The overlays' Edit placeholders are fixed English words ("Preset Name", "Track Title", "Artist"), shown only in
  Fullscreen Edit when there is nothing to show yet.

## 4. Runtime side requests (operator, 5 Nov; run alongside the order above)

Live checklist: every open step is its own box; landed boxes are deleted at merge; keep `[~]`
validation steps and open side defects.

**Slow startup (operator, 6 Nov; awaiting the lead's cold start)**

The held-lock rule is in `Docs/Guardrails/Performance_Optimization_Contract.md` section 5, the optional-worker start
in its appendix.

- [~] D1 run (1B.14 harness): cold start with `--usage`, then the lead reads the log:
  - [ ] No `UI_CALLBACK` / `FEED_GUI_DELIVERY` line exceeds a frame (the 166-240 ms lines of 6 Nov were not
    reproduced offline: 0.1-15 ms per source; treated as post-block backlog on a 97-100% CPU machine).
  - [ ] The first `collect_ms` is small.
- [ ] Side defect: a prefetch batch asked for before the optional image_prefetch child is ready fails as "not
  running" (a logged `[PREFETCH]` error); that batch is not retried.

**Spline Curve (`devcurve`) "more alive while keeping the flow" (second cut; awaiting lead review)**

Contract: guide section 13D -> DevCurve. Evidence: `.artifacts/evidence/visualizers/devcurve/reactivity/20261105_reactivity/`.

- [~] Lead review on the rendered before/after WebPs (loud end and a quiet passage, P1/P6): the second cut reads
  more alive while keeping the flow.
- [ ] Open: the strongest preset's bass stays ~18% below pre-work main's loud RMS (a smooth wave cannot
  match a slope-limited triangle at the same slope).
- [ ] Open: the quiet-passage evidence is one recording's cold start (9 kicks).
- [ ] Open: a capped layer shows the swell less (it lives inside the body's share).

**Waveform logical tick starves the render thread under game load (quiet-machine game60, 6 Nov)**

This is the Graphics Backend Decision's "optimise the logical tick first" step before trigger 2 can be judged.
Evidence `.artifacts/evidence/performance/live_check/20261106_quiet/`. Baseline to beat (main, game60): Waveform
P1/P4 tick median 8.5/8.3 ms (p90 14.4/14.0), GIL held 73-75%, render-mode 16-17 ms, 41-44 fps; same session
P1/P4/P7 43.5/42.7/37.6 fps, tick 8.5-8.7 ms (p90 14-16), GIL 0.75, P7 64% late frames; under the same load Neon
Lake runs 89 fps, Spectrum 90, Bubble 63, Extruded Bubble 5.9 ms / GIL 0.53 / 55 fps.

- [ ] Profile the LIVE logical tick (offline the Waveform dynamics are ~1.3 ms and the whole tick replays in ~1.5 ms;
  the live cost is elsewhere: capture, packet build, field/strand/spark work). Offline ticks above ~16 ms are gen2
  GC (86-161 ms, about one per 5,500 ticks), not Waveform work.
- [ ] Record the logical thread's own CPU time (`time.thread_time`) beside the tick's wall time in the live check,
  so the wait share is a number (a no-load P4 run measured a 7.49 ms tick median; about 6 ms of each live tick is
  likely spent waiting for the GIL held by the render/GUI threads). Switch-interval tuning stays banned by the
  Performance Optimization Contract.
- [ ] Cut what the profile names, with byte-identical output (Preset 4 bit-exact with tag
  `waveform-baseline-2026-11-05`).
- On the default path the tick runs in the engine worker (P2; measured there in item 7). The boxes above matter for
  `--viz-in-process` only; the lead decides whether they still pay.

**Widget/Settings material appearance: Awaiting Validation**

Active work: section 1A, items 1.7/1.9. Owners: `Docs/Architecture/Card_Surface_Materials.md`,
`Docs/Architecture/Settings_Theme_Architecture.md`.

- [~] D1 run (1B.14 harness), lead review of grabbed frames, in the running app:
  - [ ] The inner rim.
  - [ ] Transport, mute and volume.
  - [ ] Dark and light palettes.
  - [ ] Linked material choice.

**Widget theme legibility (open)**

- [ ] Theme the Weather detail asset icons: they remain white and become faint on pale cards.

**Extruded Bubble: a deep red ocean preset that truly matches the mock (operator 6 Nov, not urgent)**

The mock is `Docs/Reference/Extruded_Bubble/Targets/Originals/Preset7Goal.png`. One preset only; the shared
controls (Ember Grain, Ember Band, Lit Glass, Stream Lanes, Wake Tint) are each dormant at 0, so no other look
changes. Details: `Docs/Reference/Extruded_Bubble/Investigation.md` sections 72-73.

- [~] Lead review of side-by-side sheets (mock | ours, full resolution plus crops) of Preset 9 against the mock.
- [ ] Shells are paler and smoother inside than the mock's copper, busy-interior glass, and too many crowd together.
- [ ] Embers are partly along-stream strokes rather than torn debris.
- [ ] The lower right is far too busy (the mock's band fades out there).
- [ ] The shaft corner lacks its bright glittering core.
- [ ] Faint surface ripples at the top.
- [ ] Side defect: the near (defocus) layer stair-steps the rim of a large near shell on some frames (seen with Lit
  Glass off as well).
- [ ] Side defect: `tools/release_media.py` cannot render Waveform Ribbon showcases: the replay raises "Raw musical
  replay requires current PCM reanalysis" because `replay_clip` never drives
  `tools/visualizer_replay/pcm_reanalysis.py`.

## 5. Watchlist (observe during normal use; reopen only on evidence)

- **Debian diagnostic teardown SIGSEGV (3 Dec):** one source Vulkan take with a rejected per-frame queued
  background observer crashed in PySide queued signal delivery at shutdown. The retained synchronous observer
  passes the repeated take; the exact crash owner is unproved. Do not restore the rejected observer or generalize
  a Qt lifetime fix. Reopen only with a repeat and receiver/lifetime evidence. Receipts and boundaries are in
  `Docs/Future_Work/Linux_Native_Core_Investigation.md`, product-route proof admission correction.

Live checklist: every box is an observation or a fix owed on evidence; delete an item when its evidence closes it.

**Freeform fullscreen shell composition (Sphere / Extruded Spectrum)**

Implementation and automated native sizing/grounding, orbit/placement contracts, wallpaper resource replacement,
display-transfer return and ordinary restore checks are complete (expanded plan §0.6 owns the evidence). Actual
covered-wallpaper Crossfade and full-shell appearance have no reported failure and are observations during normal
use, not active Awaiting Validation debt. Reopen only on a concrete recurrence or failing automated control; do not
request an operator run or bypass the existing live-run hold merely to close this completed slice.


**Intermittent freeform cursor/Visualizer trapping (operator, 1–2 Dec; ES / Sphere)**

The reproducible stale Alt-orbit handover defect is fixed and automated checks are complete (89 focused hidden
checks; `fef8bac8d`). Proof and limits: `.artifacts/evidence/native_core/freeform_pointer/20261202_handover/slice_receipt.json`.
The original intermittent physical confinement incident is not separately attributed; it is not an active validation
blocker. Reopen only on a fresh recurrence or failing automated take, with native clip/grab facts at the first trapped
edge and the orbit/adjust → Custom drag → save/close sequence. Original evidence:
`logs/evidence_chest/logsb218595b28.zip`, 1 Dec 14:21:50–14:23:00. Do not infer a leaked clip from a missing cancel log
or attribute onset to the later overlay-close guard. No operator validation is owed merely to close this slice.


**Extruded Bubble response during sustained playback (operator, 23 Nov)**

- [ ] Reopen if a failing take reproduces a persistent relative delay against a good take with the same profile.
  The supplied `logs/evidence_chest/logs077d6cc043.zip` has frame delivery but no independent audio-output clock.
  Matched recorded PCM, actual D1 worker snapshots, 4K shell pixels and the Realtek loopback comparison found no
  sustained fullscreen-start phase shift. The controls detected deliberate late PCM and late shell motion with fresh
  frame stamps. Keep the playback ramp and R-219 optics. Align independently timestamped audio output with callbacks,
  EB target and shell radii, and swaps before considering a change. Receipts are under
  `.artifacts/evidence/visualizers/extruded_bubble/fullscreen_start_latency/` and
  `.artifacts/evidence/visualizers/extruded_bubble/response_pixel_radius/20261123_live_d1_cold_124/REPORT.md`.

**Engine worker and platform (reopen only on evidence; no simple test exists)**

- Linux engine-worker verification from the admitted port is recorded in
  [`Linux_Plan.md` §2](Linux_Plan.md#2-ordered-checklist): Debian WSL2 transport/worker, packaged identity and
  software-Vulkan product execution passed. Residual provider/distribution checks remain there; reopen the engine
  worker here only on new product evidence. `--viz-in-process` remains the diagnostic escape. No duplicate Watchlist
  dispatch.

**Neon Lake (`shockwave_grid`) camera step on real music (pre-existing)**

Preset 1 on 1985_loud1 between 42.054 s and 42.075 s: the whole land shifts ~8 px down in one frame and stays (mean
step 8.5/255 against ~1.3; replay parameters and presentation identical across the two frames, Terrain Reaction
bands smooth).

- [ ] Find the owner (camera floor / reaction normalisation) with `tools/neon_lake_capture.py --clip ... --start 41.9
  --duration 0.3 --fps 90 --all-frames`.

**Neon render tests load-sensitive under parallel runs (5-6 Nov)**

`test_neon_lake_renderer.py` (once, pass-5 merge gate) and `test_neon_scene_materials.py` (once, pass-5 branch) failed
under parallel load and passed alone; the re-run overwrote each log, so the failing test is unknown (most likely a QSG
clip probe timing out).

- [ ] Next time it fails, read `logs/pytest_isolated/<file>.under_load.log` (the isolated runner now keeps the
  parallel-run failure) and fix the probe's timeout or synchronisation rather than rerunning.

**4x MSAA repeat-render noise (driver, 5 Nov)**

Mechanism and the shared comparison helper `tests/_msaa_render_noise.py`: `Docs/TestSuite.md` ("4x MSAA repeat-render
noise").

- [ ] Reopen if a driver update or another GPU shows the noise gone or larger.
- Parity gates judge single-sampled targets and report product sampling beside the path's own repeat; the noise
  is attributed only as far as "the mode's own passes".

**Display Settings capacity (physical hotplug)**

- [ ] On a real monitor disconnect/return or explicit reauthoring, Settings' current-screen rows and
  selections/bindings stay coherent.

**R38 hover display-transfer glyphs (physical topology)**

- [ ] Watch glyph hit/tooltip/fade and transfer on unequal-DPI screens and monitor unplug/return (equal-DPR pair
  passes).

**Steam Games You Follow images**

Many update entries lack images. A generic game cover existing is not proof an image is missing.

- [ ] On a report of missing images: audit URLs, redirects/statuses, cache keys, game IDs, fallbacks, dedupe and
  selection order (including artwork fetched but rejected downstream).
- [ ] Then prefer image-bearing updates without suppressing legitimate no-image entries.
- [ ] Instrument attrition and compare natively with Feeds (the lead's own comparison; no operator step).

**Steam artwork 404**

- [ ] Asset hash `9b4a68b51c5f` (23 Oct MC run, `logs/run_matrix/2026-10-23_idle_hint_shaft/`) and earlier
  `4b349d51e996` / `3f5b734df3c5`: decide stale metadata vs genuinely missing CDN asset before changing lookup.

**Monitor power/wake**

- [ ] Exercise: display off, > 30 s off, rapid off/on, reordered return, both selected displays absent; widgets keep
  physical assignments and CUSTOM geometry.
- [ ] On recurrence record timestamps, remaining screen, flavour, Interaction Mode and wake/exit input (history:
  R-79).

**Refresh contention**

- [ ] Correlate FEEDS/Gmail/Reddit queue/claim/publish/retire with transition delays in a natural dual-display trace
  (fairness, no post-transition stampede, retained last-good content).

**15 s usage-sample hitch (unexplained, not reproduced)**

31 Oct MC run: a 95-121 ms freeze of the GUI, render and logical threads at every `--usage` sample, because the
sampled tree held 7 processes / 233 threads (normal 3 / ~55); the four extra descendants used the GPU and are
unidentified. The next MC run and an invisible live check were normal.

- [ ] On recurrence read the sampler's `[USAGE] topology added ... name= parent= threads=` lines (one per process
  entering the tree), identify the extra processes, then decide whether the sampler must exclude/outsource them.
- [ ] Seen again 8 Nov with a normal tree (design doc step 6 "Gate 3 record"): every sample stalled the render
  thread 71-106 ms; `collect_ms` ~13 ms per process walked at 87% system CPU (23 ms for 4 on an idle machine).
  Main-side on both paths; the engine worker adds one process to the walk.

**Cross-display Media shortcuts**

- [ ] Delivered once on the other display, when exercised.

**Music recorder**

- [ ] 60-second clip, signal/history, cancel and mixed-DPR UI, when recording is needed.

**Helper breadcrumb diagnostics unavailable**

Current native MC evidence logs no access to `C:\ProgramData\SRPSS\logs\scr_helper.log`. Separate from Waveform
rendering.

- [ ] Inspect the helper/log-path authority before relying on that diagnostic route; do not hide it behind a silent
  local fallback.

**GitHub Remote builds**

`Docs/Guides/GitHub_Remote_Build.md`. Installing a remote-built product on an ordinary user account is the
"Installed builds" entry below; the frozen run of 1B.14 covers the artifact.

- [ ] Retire superseded native run43937313108 (`e15efeda1`, token20261116_211445_549725) when GitHub permits:
  REST reports queued/no jobs, while cancellation returns409 "not been queued yet" and token discovery cannot
  identify it. No local publisher is running. Do not redispatch that token or publish its older artifact over the
  validated c53e3fe27 module. This service-state cleanup is non-blocking.
- [ ] The tab's Linux job runs beside the Windows runs on its own process owner (never holding their retrieval) and
  a stop cancels its run even before it was followed; tested with fakes only, so the next Remote run with Linux
  selected is its first real one: read its log and fix what it shows.

**Bubble / Extruded Bubble "terrible performance" reports**

Reference: on the quiet machine Bubble P1 ran 65.9 fps (tick 1.47 ms, GIL 0.13) and Extruded Bubble 45-69 fps; the
6 Nov report was our own load (97-100% system CPU). Heavy load runs are the lead's only.

- [ ] On a new report, read the log's system CPU first: a load-driven reading is not a product defect; otherwise
  reproduce on the quiet machine against those numbers.

**Displays off -> presentation pauses entirely, resumes clean (needs the machine's own screen timeout)**

Contract: `Docs/Architecture/Compositor_Architecture.md` -> Display power.

- [ ] When a heavy preset (Waveform Ribbon (`waveform_ribbon`) Preset 1 or Neon Lake (`shockwave_grid`)) is left
  overnight and Windows' screen timeout turns both displays off (not the panels' own buttons: an HDMI panel that
  stays enumerated gives no signal and the TV rejects DDC/CI queries; operator decision 6 Nov: no Screens Off
  command, the burden stays off the user; they enabled the power plan's display timeout), notice the saver's CPU/GPU
  in Task Manager while dark, whether wake input reaches the saver, and the first seconds after wake (a stale frame,
  a jump or a hitch). Run with `--frame-trace --usage`; when something shows, read that trace and reopen here.

**Load runs the 11 Nov session did not cover (reopen only on evidence)**

- [ ] The 600 s Waveform Preset 4 and Bubble GC runs with `--frame-trace` (gen1/gen2 pauses per hour) and a long
  run with several Settings round trips (one 85 s run with one round trip was clean: re-frozen, no barrier
  timeout).
- [ ] The two-monitor canonical game60 outlier (48.6 fps once, 7 Nov, never repeated).

**Installed builds as an ordinary Windows user (no such account or fresh install exists to test on)**

Durable behaviour: `Docs/Reference/Visualizer_Studio.md`; evidence:
`Docs/Audits/Studio_Camera_And_Fullscreen_Overlay_Self_Audit_2026-11-09.md` and
`Docs/Historical_Bugs/R-182_Installed_Preset_Files_Lacked_User_Modify_Permission.md`. Source-level file/Qt checks do
not establish installed ACLs; the frozen run of 1B.14 covers the artifact, not an installed ProgramData tree.

- [ ] On a freshly installed Screensaver or Dashboard build as an ordinary Windows user (when one is available): the
  installer grants Modify on the shared ProgramData Visualizer preset tree **and its existing files**; Save and Save
  Camera over a shipped preset work; Save As and reopen work; Save As New Preset's file dialog lands in the right
  folder in an installed build (ProgramData's shared preset tree). If one fails, fix the installer's ACL grant
  (R-182).

**Frozen release gate (operator scheduled)**

- [ ] Screensaver and Diagnostic from one compile.
- [ ] Dashboard and Reddit Helper installed startup/exit.
- [ ] Settings/widgets/cache/audio and installer behaviour.
- [ ] Installer logs and obsolete-file removal in both curated theme/preset trees. Both sources declare whole-tree
  replacement; verify Diagnostic now reads that installed theme tree too.

**Conditional evidence only**

- [ ] Original Bubble tiny-radius judder (R-105) needs a new reproduction.
- [ ] Dual-display reboot recovery (R-134–R-145) needs a new reproduction.
- [ ] The 90 Hz versus 60 Hz investigation stays off limits.
- [ ] Extruded Bubble stream-speed trace (28 Nov): p9 matches the 22 Nov archive; p1 tracks the music less (newborn
  correlation 0.91 -> 0.73, older 0.81 -> 0.71), likely the authored stream-speed range (`76babf089`). Not chased
  unless the operator sees it.

## 6. Shared 3D architecture: now inside section 1, item 8b

Kept as the target of the documents that cite "Current_Plan §6". The shared 3D primitives (S3D-1 to S3D-7) are
stages N3, N4 and N6 of item 8b, where the old ids are mapped; there is nothing else here.

## 7. Visualizer modes (backlog; when admitted, one at a time in this order)

### 7.0 Method: production components first, Lab host first, then product admission

Extruded Bubble and Waveform proved the value of a Lab for discovering the visual target before product plumbing
obscures it. Keep that advantage, but **do not repeat the old prototype-then-port pattern now that the native core
exists**. For every newly authored post-flip mode, the mode is Lab-first while its reusable implementation is
production-component-first: renderer/simulation/material/geometry pieces land in their final native owner, and the
Lab is a thin offscreen host that composes those exact pieces. There must never be a disposable Python/OpenGL
renderer, duplicate solver, second clock or giant later "now implement the Lab in production" rewrite.

- [ ] **Target first:** the mock/concept package and its low/high pair; write the mode's contract and hard gates (from
  its brief) into its focused doc before code.
- [ ] **Shared/native components first:** admit each independently useful primitive or mode-owned native component at
  its final owner with its own bounded harness/negative controls. A Lab may motivate the component and exercise it,
  but must not own a shadow implementation that production later ports.
- [ ] **Thin Lab host:** `tools/labs/<mode>_lab.py` composes the target scene offscreen from those exact native-core
  components, with explicit camera/logical time, fixture/replay inputs and temporary free knobs, but no
  Settings/preset plumbing. No new Python OpenGL scene code, renderer, physics implementation, DSP lane, scheduler,
  camera controller or persistence authority.
  - [ ] Reuse the host/context/target and ownership contract in `Docs/Guides/Visualizer_Labs.md`; from the native
    core onward use its hidden/harness host rather than rebuilding scene ownership in Python.
  - [ ] Iterate on rendered stills and recorded-input motion (**mock | Lab**) until the art/physics is close enough
    to decide the real control vocabulary and any optional higher-order geometry.
- [ ] **Promote the same composition into production:** register the mode and bind those already-proven components to
  typed Settings, mutable presets, the sole Visualizer logical clock, lifecycle/capability admission and the shared
  Studio. The Lab and product differ in host/input/control plumbing, not in renderer or solver implementation.
  - [ ] Convert only useful Lab knobs into durable controls; do not fossilise exploratory parameters into Settings
    before the Lab proves they are meaningful.
  - [ ] Diff Lab versus production effective inputs/key mappings, then judge **mock | Lab | ours** with the per-mode
    capture path on recorded real music and the measurements in `Docs/Guides/Visualizer_Visual_Tuning.md`.
- [ ] **The Lab is a waypoint and regression instrument, not a parallel product:** retain it because it is cheap and
  useful, but no feature is "finished in the Lab" while a separate production implementation still has to be written.
- [ ] **Same-scene low/high proof, measured cost, dormancy and retirement** before calling any stage done, including
  the live-shape check under the calibrated game load (`tools/visualizer_live_check.py --load game60`, budgets in
  `Docs/Guides/Visualizer_Change_Checklist.md` 1C); the operator gives final sign-off.

### 7.1 Waveform Ribbon (next)

This is the single live list of reported failures, proposed corrections and required evidence (Awaiting native
validation/operator judgement). Tests establish mechanisms, not visual acceptance. Work first on
body/audio/accents, then grounded camera/viewport and replacement atmosphere. Binding references:
`Docs/Guides/Visualizer_Reactivity_Authoring.md` sections 13A-13C; control/design ownership
`Docs/Reference/Waveform_Ribbon_Migration_Plan.md` (recorded measurements: its section 8); motion targets and recorded
bake-off `Docs/Reference/Waveform_Ribbon_Lab_Plan.md` section 5.1. Keep C-primary elastic response and A's accumulated
twisting.

**Reactivity milestone baseline (operator, 5 Nov): tag `waveform-baseline-2026-11-05` (= `e598155d`)**

Pulse and Centre Out "like night and day"; logical cadence survives heavy game load; **Preset 4 is the reference**
("let us not lose this"). Preset 4 keeps Breathing 0 (exactly the baseline dynamics).

- [ ] Every later dynamics change shows, on the recorded clips, that Preset 4 is unchanged against this tag (or names
  the improvement for operator sign-off).

**Operator-selected recovery baseline (3 Nov)**

`Docs/Reference/Images/Waveform_Ribbon_Material_Baseline_20261103.png` and its `.capture.json` preserve the exact
chosen image/settings/source; the baseline settings are applied to Preset 3.

- [ ] Use this material direction; do not darken the background or lower the floor's colour level. Retain this
  reference before further work.
- [ ] Floor brightness is provisionally approved, not the entire floor/atmosphere.
- [ ] Remaining lumps and reactive detail still need improvement.

**Fixed-scale rework v7 (operator sign-off owed on Preset 4 and the trade-offs)**

No adaptive memory (the Adaptive Response toggle is retired), Kick Accent bounded at 15% of the roll (Preset 4
ships 0), the floor lift bounded by the card's top edge. Lessons of the rejected v4:
`Docs/Guides/Visualizer_Reactivity_Authoring.md`; measurements: Migration Plan section 8.

Trade-offs against main, for the operator's sign-off or a request for the tag's exact Preset 4 dynamics (the decision
is in section 2):

- Preset 4 visible amplitude p10/p50/p90 -4/+4/+5% and 3 s contrast +4.5% against the tag (inside the +-10% gate).
- Preset 7 roll 1.12x; P7 saturation higher on two songs (10.2% / 6.8% against 3.4%).
- Kick peaks 1.6-6.4% under main in 6 of 16 song-time bins (worst P7 0-15 s) and 6-11% over it in sustained loud
  bins.
- Quieter-after-loud kicks 8-27% under main by design (a quieter passage is no longer re-normalised up).
- Top-row spark density up to about 2x main.
- **Floor first (7 Nov, operator: "rather it goes a bit higher when it has to than clips"; supersedes top edge
  first): Preset 4 change for sign-off.** `TROUGH_LIFT_MAX` 1.5 -> 3, `TOP_GIVE_BACK` 1.5; Floor Give (P2) and Static
  Height keep 1.5. Preset 4's lift p50/p90 .75/1.48 -> 1.01/2.19 at 1282x1005 (the ribbon rides ~.7 world units higher
  at p90, at most 1.5 higher, in loud passages) and no longer dips into the floor (7.8% -> .1%).

- [~] Lead review on the music-vs-response traces (`waveform_music_response.py`; chain7, every preset and Reaction
  Mode; 7 Nov):
  - [ ] Group Wave registers single kicks least: P7 as authored born rise .03-.06 per kick, P7 forced to Travelling
    Pulse .16-.30, and 46% of P7's kicks raise its born swell by under 1% of its range (Travelling Pulse 25%).
  - [ ] Whole Swell plateaus in flat loud songs (P6 song 2 saturated 20%, ws_P1 15%): the music's RMS is flat there and
    beats ripple the plateau, so it reads as sustained, not pinned.
  - [ ] Song 1's sparse intro (big isolated kicks in the PCM) barely moves any preset while the carry-over from song 0
    decays (re-scale gap .37-.50 on most presets).
- [ ] At the 640x560 card: P4 Anything's crest-clipped share is 6.2% against main's .4% (crests graze the top edge)
  and P4 Rag Doll 2.1% (.4%); crests above the top on .2-1.1% of ticks (main 0-.1%).
- [ ] P5 and P6 do not fit a 640x560 card with any setting (floor 32-43% and crests above the top 16-36% of ticks;
  rendered crest clipping 14-47% against main's 2-16%): authoring, their bodies are taller than that card.

**Preset 7 and the other reaction modes (operator log `logse7a84d332e.zip`, Rag Doll; awaiting the lead's review)**

Complaints: no decay/breathing in soft passages, sustained passages with changes read almost flat, a swell to full
power as the song got QUIETER. Preset 7 is Group Wave (song 31-123 s in the log; the recorded clip is song 70-130 s).
Evidence `reactivity_preset7/20261107_reactivity_preset7/`.

- [~] Lead review on a rendered showcase WebP and the music-response trace of Preset 7 (bodies are smaller in loud
  passages now that the uniform inflation is gone: sustained-loud visible amplitude 6.4 -> 5.4).
- [~] Lead review on rendered Whole Swell (Preset 6) strips: it sits at its soft bound in all music by design (one
  global level; de-saturating it barely changed the visible body, so it was left).

**Breathing + anchored history ends (awaiting the lead's review)**

Evidence `.artifacts/evidence/visualizers/waveform_ribbon/breathing/20261105_breathing/`.

- [~] Invisible run on recorded music and lead review of the animated WebP: soft passages let go between swells (0.7
  in every preset but 4) and a quieter passage after a loud one stays quieter.
- [~] Lead review on a rendered side-angle WebP: the tail no longer staggers at side angles.

**Four-ribbon maximum and Preset 3 (Awaiting Validation)**
The operator's maximum is four ribbons (it overrides the first board's decorative count label); Preset 3's paired
target uses four.

- [~] Lead review on mock | ours sheets (full resolution plus crops): validate Preset 3 against
  `references/Preset3Goal1.png` and `references/Preset3ReactivityGoalExample.png`:
  - [ ] Teal/orange contrast.
  - [ ] Readable lattice/twist/strands/particles.
  - [ ] Continuous wet textured floor.
  - [ ] The large quiet-to-peak geometric change shown.
- [ ] Native low/high/recorded captures must reach that range without pinning or swapping scene/camera identity.
- [ ] The recorded draft still needs visual correction: white/rope-like overlaps, repeated continuation, weak/dark
  atmosphere and a poor floor/contact strip remain rejected.
- [ ] Do not equate source tests, particle/root counts or larger amplitude with reference fidelity.

**Reaction: travelling energy pulse + four Reaction Modes (awaiting the lead's review)**

Design: Migration Plan "Current reaction model"; decision record in the audit doc, decisions 7+; evidence
`.artifacts/evidence/visualizers/waveform_ribbon/studio_20261105/modes/`.

- [~] Lead review on rendered strips and music-response traces: Travelling Pulse (default), Frozen Past, Whole Swell
  and Group Wave read right on recorded music (flow-rule and twitch tests exist for every mode).
- [ ] Group Wave still reads close to Travelling Pulse on rendered strips (it keeps the summed travelling field; its
  sets need their own pass), and its Pulse Width is not yet the band core the other two modes use (operator: "a
  relatively small horizontal width and the full vertical width").
- [ ] Pulse bands' colour edges read crisp at Pulse Falloff below ~1 on wide bands (Preset 5's vertical colour
  columns); judge on the operator's look whether the light's falloff should follow the geometry's broader envelope.

**Particles (candidate)**

- [~] Lead review on rendered crops and a WebP: crest-weighted, distributed births in each ribbon's colour, visible
  >=1 px cores with soft halos, gentle fade; swells gather particles (Pulse Particles).
- [ ] Open: still sparser than the high-react reference (admission-limited).

**Strands: rare, 3-5 seconds TOTAL life**

The latest operator correction supersedes the proposed 30-second fade.

- [~] Lead review on a rendered strand WebP: preserve the approved non-flickering look and make appearances much
  rarer.
- [~] Same review: use most of a configurable 3-5 second lifetime for a gentle tip-first fade.
- [~] Same review: reactivation restores them smoothly, with glow and movement/growth (retain the approximate 20%
  repeat extension), without abrupt respawn or pulse reset.
- [ ] Prove quiet/peak lifetime handles, tip/root fade ordering, slow decay, partial-fade reactivation and
  direct/reflected appearance.
- [ ] Retain birth look during travel; finite history eviction must not cut off a visible unfinished fade.

**Colour, floor and mist (candidates; awaiting the lead's review)**

Evidence `studio_20261105/floor4/`; measurements in Migration Plan section 8.

- [~] Lead review on rendered sheets: lattice sheets (V3).
- [~] Lead review on rendered strips: wet concrete with stable soft coloured reflection mass (no horizon line, no
  flicker-prone streaks; operator prefers smeared colour to streaks).
- [~] Lead review on rendered sheets: one bounded night medium with a slight local ribbon tint (strong Local Light
  can no longer wash the frame).
- [ ] Wide sheets (P2) still graze the floor on ~60% of ticks: optional Floor Give (below) lets the wet floor dent
  under them instead.

**Fixed response, break-proof Breathing, Kick Accent (operator, 6 Nov: "when it went suddenly quiet everything become
more reactive ... Adaptive is a very problematic approach"; "many sustained kicks ignored"; awaiting the lead's review)**

Geometry drives are a fixed function of the real-music scale (the Adaptive Response toggle is retired). Preset 4
differs from the tag only through it, Kick Accent and the floor lift: compare against the tag with Kick Accent 0.
Range audit: `.artifacts/evidence/visualizers/waveform_ribbon/reactivity_preset7/20261107_reactivity_preset7/rangeaudit_*.txt`.

- [~] Invisible run on recorded music and lead review of the music-response traces: the fixed response, Breathing
  and Kick Accent.
- [ ] Rotation's drive is never above .36 on any recording (its Peak handle is never reached).
- [ ] Light/Colour/Sparkle/Highlights, Width and Lift never reach .8 on three or four of five songs: those
  calibrations (not the response gain) are the remaining Range losses.
- [ ] The music's return after a break still dips for about a second while the shared passage level climbs back
  (return window 12-55% of the unbroken clip on every arm, main included).
- [ ] Preset 3's quieter-after-loud kicks are 4% under main's (every time bin is above).
- [ ] Soft passages swing less in absolute terms (3 s contrast .21 vs the adaptive gain's .30) and loud ones .11 vs
  .16.

**Floor Give (operator, 5 Nov: "the floor can deform inwards, allowing crests"; awaiting the lead's review)**

Evidence `.artifacts/evidence/visualizers/waveform_ribbon/floor_deform/20261107_floor_deform/`; design in the
Migration Plan's Floor bucket.

- [~] Lead review on rendered stills and a WebP: where a lower edge comes down onto the floor the wet floor yields in
  a soft dent, so troughs stay round and dip in instead of flattening: in the visible frame P2 reaches the floor
  only in the ragdoll loud end (about 49.5-52 s); P3 never does, so it is unchanged there.

**Pulse Rim (operator, 5 Nov: "where the pulse is that section of the ribbon's rim can be even brighter with
falloff"; awaiting the lead's review)**

Evidence `.artifacts/evidence/visualizers/waveform_ribbon/pulse_rim/20261107_pulse_rim/`; design in the Migration
Plan's Reaction bucket.

- [~] Lead review on rendered strips: the rims (line and rim glow) brighten on the pulse with the field's own smooth
  falloff, in every Reaction Mode and both Travel Directions.

**Swells reach the Preset camera already faded (Presets 1-3; awaiting the lead's review)**

Evidence `reactivity_preset7/20261107_reactivity_preset7/` (`visibility_tag_vs_final.txt`, `kicks4_table.txt`,
`sheets/*_p1..3_*`); design in the Migration Plan.

- [~] Lead review on the rendered sheets of Presets 1-3: edge swells arrive in view at strength.
- [ ] Open: on Presets 1/3 the rim's swell-to-elsewhere contrast (1.11/1.17) is still below Preset 4's (1.27).
- [ ] Open: the no-twitch probe's .02/.01 bounds only held because its swells never reached the cloth (in-view
  .028/.012).

**Travel Direction (operator, 5 Nov: "Travel Direction ... chosen in the studio ... an important basic need";
awaiting the lead's review)**

Evidence `.artifacts/evidence/visualizers/waveform_ribbon/travel_direction/20261107_travel_direction/`; design in the
Migration Plan's Flow bucket.

- [~] Lead review on a rendered WebP of a live change: it fades out, swaps while hidden and fades back (0.6 s each
  way).
- [~] Lead review on rendered strips: Left To Right mirrors history, pulses, held swells, Tilt Shift, sparks,
  strands and floor give.

**Dense highlights, moving colour and rim glow**

- [ ] Playback still lacks rewarded high-energy density and glow: verify local crest/high-power colour, bright
  tunable rim/glow and denser highlights against actual music, including quiet/loud differences.
- [ ] Consumer reachability does not establish visible strength. Keep both range handles effective.

**Idle and first-play blackout**

- [ ] Keep subtle low-energy body motion and the same ready scene on first play; no blackout, re-priming or scene
  reset.
- [ ] Test cold playing-before-start, silence, pause/resume and source changes.
- [ ] Idle must not emit fake musical hits or particles.

**Dynamic Floor independence**

The operator found floor ON more responsive. Controlled full PCM now proves identical body/birth packets and typed
events OFF/ON on four clips.

- [ ] Prove lively OFF response by ear/eye against the guide's standard; raw parity alone does not establish musical
  response.
- [ ] Preserve the existing FFT/bus raw-reference policy, mode-switch/reset and stale-compute fences, plus accepted
  Bubble/EB behavior.

**Grounded camera, near-flat tilt and infinite view**

Perspective is the only projection and retains its positive clip contract. Native
geometry and persistence tests alone cannot establish feel or beauty across moving audio, view and viewport extremes.

- [ ] Stable eye height above the floor, approach/retreat and bounded left/right orbit, waveform always in view and no
  escape into ugly areas.
- [ ] Admit a genuinely near-flat tilt with visible floor.
- [ ] Keep eye/basis, navigation, editor markers and saved pose under the shared owner; preserve continuous/infinite
  body with no exposed ends and complete Edit scaffolding.
- [ ] Reproduce the new cut-to-black at one end and staggered entry at the opposite end against recorded wide/angled
  playback.
- [ ] Current visual route (operator delegates the choice): a restrained long-lens Perspective primary view,
  calibrated with a farther physical eye and narrow lens together; preserve stable height, bounded orbit and actual
  camera movement; no camera-dependent actor density or audio compensation.
- [ ] Judge colours, restrained reactive twisting, floor material and full-scene mist together against the references
  before acceptance.

**Floor coverage, collision, reflection and viewport changes**

- [~] Lead review on rendered frames (D1 run, 1B.14 harness, for native pixels): the floor now intersects the same
  physical camera's pixel rays with the infinite world plane, covering foreground/far ground while actor clipping
  remains unchanged. Finish the unified atmosphere before visual judgment.
- [ ] After the strand slice, draw ground all the way through the foreground and beyond the waveform into heavy dark
  mist that GENTLY thickens until no horizon line is visible. A strip of reflections over black is rejected.
- [ ] Keep actors and physical floor contact correct, with smooth waveform collision rather than clipping.
- [ ] Compare identical snapshots at canonical/wide/tall/large sizes in Perspective; inspect reflection
  normalization/filtering separately.
- [ ] Preserve live reflectivity/tint/brightness and the shared resize contract; no audio-gain compensation. Columns
  remain secondary.
- [ ] Additional explicit rejection: material outside the core reflection is practically invisible. Validate readable
  dim texture across the foreground with reflection and atmosphere both OFF, then under the unified night medium;
  increasing reflection alone cannot satisfy this. The current candidate restores filtered concrete/roughness and
  ambient light.

**Unified atmosphere (candidate)**

Replacement medium in place (old banks/fringe/floor haze removed); P3 density 0.06-0.09, P1/P2 0.055-0.075.

- [~] Lead review on rendered sheets: the darker bounded haze with capped local tint.
- [ ] Open: the retained moving-body wake needs measurement.
- [ ] Open: the loaded fog cost gate (P2/game60 render median was over budget) needs measurement.

**Waveform Studio (replaces the rejected builder UI)**

In-process, reusable (mode registry + switcher; Extruded Bubble is a second real adapter) Qt Quick Studio per the
operator's design pack; Settings > Custom opens it. Contract: `Docs/Reference/Visualizer_Studio.md`.

- [ ] Remaining mock parity.
- [ ] Real-window checks on hardware: visible window; native Settings hide/restore; exit timing via `[STUDIO] retire`
  logs; per-monitor DPI.

**Live performance and truthful evidence**

Offline GPU at the live card size: P2 7.2-7.6 ms with strands, 6.0-6.6 without (strands ~1.1 ms); logical tick budget
2.5 ms (measured history: Migration Plan section 8).

- [ ] Run all three presets under matched recorded PCM/game60 and admitted camera extremes.
- [ ] Verify the ACTUAL applied configuration, audible input and rendered features before interpreting timings
  (requested CLI settings can be overwritten by curated activation).
- [ ] Profile logical preparation, birth admission, render stages and whole-frame tails; do not reduce artistic
  reaction strength to conceal cost.
- [ ] Preset 2 with persistent strands currently exceeds the render budget (~14 ms median under game60): reduce
  repeated submission/preparation and prove tails without weakening the approved strands.
- [ ] GPU re-measure now that Floor Give has landed, then the game60 live check.

**Chosen first: the smallest contained scene and the first consumer of S3D-1/S3D-5** (it uses no population, S3D-2)

Brief and hard gates: `Docs/Future_Work/Waveform_Ribbon.md`. The detailed working checklist and visual target custody
live in `Docs/Reference/Waveform_Ribbon_Lab_Plan.md`; reference packages under `references/` are local/operator-owned
and intentionally absent from ordinary source handoffs. The scene is world-first through the shared framed Perspective camera:
wet reflective concrete floor, waveform and full-scene night fog, with no visible horizon/sky/floor edge; the waveform
clears and softly lights the mist.

- [ ] Preset/control migration and recorded-audio calibration come only after the lab look is credible.

**WR-07/08 production candidate: finish admission**

Reaction design: Migration Plan "Current reaction model".

- [~] Lead review on rendered strips and a WebP: preserve constant history flow, no time-varying axial scaling,
  smooth curves, particles/free strands and fog clearance by the actual body.

**Full controls/editors, four-ribbon capacity and three presets: finish admission**

- [~] Lead review of rendered Studio frames: expose bend/torsion/stretch/twist/rotation and accent ranges,
  source/curve visual tuning, ribbon/gradient editors, and floor reflectivity/tint/brightness.
- [ ] Every reactive range needs actual quiet/peak consumer proof for both handles (the range audit, lead-run).
- [ ] Retain mutable authored presets and prove Save/Cancel/Restore and runtime source reachability (focused tests
  on the real SettingsDialog).

**Framing, timing and acceptance**

- [ ] Prove hidden ends/history bounds and body/head-to-visible delay across admitted sizes/camera poses.
- [ ] Replay real quiet/middle/hot/silence/hot-start windows with unshifted audio, inspect lab/production parity and
  audit range headroom.
- [ ] Close shared lifecycle/cost/dormancy gates and run `tools/visualizer_live_check.py --mode waveform_ribbon --load
  game60` before WR-09 acceptance.
- [ ] Lead visual/native judgement at WR-09 acceptance: rendered showcase WebPs and a D1 run (1B.14 harness); what
  neither can close, and has no simple test, becomes a Watchlist entry, never an open phase (operator, 11 Nov).
- [ ] The new unified atmosphere supersedes all old fog layers. Floor-column polish is secondary to continuous ground
  and response.

**Loaded render budget**

The prior run labelled fog-OFF rendered fog because preset activation overwrote its CLI values; it is a failed fog-ON
run, not an A/B.

- [ ] Repeat the corrected actual-config live check after current source/geometry changes.
- [ ] Verify packet lease/GPU envelope/culling retirement and finite-consumer parity.
- [ ] Measure current body/birth/floor cost with the rejected volume disabled. Keep CPU reduction as a test oracle; no
  readback or duplicate live preparation.
- [ ] The replacement atmosphere must earn its own measured budget.

### 7.2 Reactive Liquid / Audio Melt Pool

A heavy viscous molten body in a real concrete chamber; must never read as Neon Lake (`shockwave_grid`) water. Brief
and hard gates H01-H14: `Docs/Future_Work/Melt_Pool.md` (mock in
`references/Reactive_Liquid_Audio_Melt_Pool_Concept_and_Architecture.zip`). Uses S3D-3 (chamber), S3D-4 (surface
field), S3D-5 (reflections), S3D-2 (droplets).

**First new post-flip Vulkan-native Visualizer and preferred first production N6.7 consumer.** Its H01-H14 art,
behaviour, camera, audio and acceptance contracts remain binding, but the implementation need not reproduce a
nonexistent OpenGL mode. Bring N6.7 online first with its focused native harness, then let Melt Pool be the first
production scene to consume it where the mock genuinely benefits. Mesh shaders may produce chamber, well, lip, floor
or higher-fidelity dynamic geometry; the liquid solver can remain bounded compute/heightfield where that best meets
the mock. A mesh-shader requirement is capability-gated rather than automatically imposed on every pass. Kelp is an
independent later/parallel artistic consumer, never a prerequisite for this mode.

**Construction rule:** follow §7.0's production-components-first / Lab-host-first method. The Lab must compose the
actual native chamber/surface/material/reflection/simulation components that production will use. First settle the
scene, liquid model and useful control vocabulary with explicit Lab inputs; only then bind the same composition into
mode registration, Settings/presets, the sole logical clock, capability admission and Studio. There is no second
"port the Lab into production" implementation phase.

- [ ] Stages with stop points:
  - [ ] N6.7/native component harnesses needed by the target, then thin Melt Pool Lab host.
  - [ ] Static chamber + framed camera in the Lab; stop unless the place/scale/orbit already reads convincingly.
  - [ ] Connected viscous surface using the production-owned solver/material components; stop unless low-react mass
        and recoil work before durable Settings are invented.
  - [ ] Musical pressure and peaks on recorded analysis inputs; decide here whether a deformable/mesh-generated peak
        path is actually needed rather than freezing the assumption into production schema.
  - [ ] Material/environment interplay and bounded droplets in the same Lab composition.
  - [ ] Production admission of the same components: registration, Settings/presets, logical runtime, Studio,
        lifecycle/capability gates, then full product acceptance.

### 7.3 Concrete Rain

Rain on a night street: music changes the pavement's water, never the street. Contract:
`Docs/Future_Work/Concrete_Rain.md` (reference `references/Low and High Reactivity Concrete Rain Comparison.png`, left
low / right high). Reuses S3D-3 (street), S3D-4 (ripples), S3D-5 (wet surface, reflections), S3D-2 (impacts, crowns,
droplets).

**Second new post-flip Vulkan-native Visualizer, after Melt Pool.** Target a small, coherent, procedurally authored
wet street / crosswalk / intersection with real pavement slabs, curb and drainage geometry, asphalt relief and bounded
mid-distance architecture; N6.7 mesh/task generation where worthwhile, normal/material/reflection and compute paths
where they are better. The original comparison's camera and authored environment are identical between low/high
reactivity captures, but separately prove modest orbit freedom (up to a believable 360-degree view of the bounded
scene, not unrestricted street traversal), stable parallax and no missing geometry or reflections. Distant buildings
may use controlled bokeh/impostor treatment where the orbit remains believable. No Blender asset requirement and
no legacy OpenGL twin for Vulkan-only geometry; the existing visual/physics contracts still bind.

- [ ] Stages:
  - [ ] Wet surface and reflection.
  - [ ] Ripples and impact rings.
  - [ ] Splash crowns/droplets.
  - [ ] Music mapping (density, impact energy, ripple complexity, reflection disturbance).
  - [ ] Scene assembly and acceptance against the reference.

### 7.4 Usu Moonscape (eventual)

Long-horizon character/world vertical: `Docs/Future_Work/Usu_Moonscape.md` (Blender work:
`Docs/Future_Work/Usu_Blender_Work.md`). Not admitted until the foundations are proven; the static silhouette approval
stays a separate hard gate.

- [ ] Prove the character/world foundations S19-S27 listed there (asset bake, skinning, animation graph, secondary
  motion, felt/fuzz, world-view projection, sphere world/starscape) plus S3D-6.

## 8. Accepted Bubble: open reviews and side defect

- [ ] Side defect (21 Nov, under the operator's game plus agents' runs, 77-96 % CPU): the
  live check's engine worker timed out on its first configure and the saver fell back to in-process. In the same
  conditions an OpenGL control drew 12 fps. Reproduce under a measured CPU load, then find the worker's configure
  deadline and why the in-process fallback runs so slowly. A slow but loaded machine must degrade gracefully, never
  fall to 12 fps.

- [ ] Side defect (lead, 20 Nov live control): Python OpenGL Bubble on Display 1 shows 1.44 hitches a minute (steady
  frames over 50 ms; `tools/frame_trace_cadence.py`: 6 gui_starved stalls, the worst a 88.5 ms swap-to-frame-begin
  gap with an 84.4 ms GUI wake gap). Native Vulkan Bubble's logical side shows the same worker gaps (10 over 16 ms,
  max 145.7 ms). Root cause first: attribute the GUI starvation and the worker's logical gaps (GIL-holding C calls,
  GC generation 2 at 36 ms, the usage sampler) on both paths, before any fix. Evidence:
  `.artifacts/evidence/visualizers/bubble/live_check/20261120_bubble_*`.

The operator accepted Bubble's drift, motion, ambient, direction and occlusion rules
(`Docs/Guardrails/Bubble_Temporal_Fidelity.md` section 23); do not reopen them. Bubble's performance work is the
native "Bubble GPU optimisation" box in item 8b (section 1's Order, step 8).

**R-170 lead review**

Evidence: `Docs/Historical_Bugs/R-170_Bubble_Shape_Dependent_Speed_And_Aspect_Modifiers.md`.

- [~] Lead review on rendered WebPs at each card size: Bubble on a tall card, a wide card and the TV card moves and
  sizes like the canonical card, and is denser on large cards.

**Side defect (found during R-170, not fixed)**

- [ ] `_apply_bubble_collision_response` smooth mode multiplies `max_disp *= 0.72` inside the per-bubble loop, so the
  in-view correction cap compounds down the list (order-dependent). Fixing it changes canonical Bubble output, so it
  needs an explicit BTF behaviour-change decision first.

**Particle glow (awaiting the lead's review)**

- [~] Lead review on the `before/` vs `after/` 4x crops and flicker strips of
  `.artifacts/evidence/visualizers/bubble/particle_glow/20261107_particle_glow/`: hot core, monotonic halo (no dark
  moat), no twinkle on drifting sub-pixel cores.

## 9. Studio for every visualizer (replaces the builders)

Operator (5 Nov): instead of a Bubble UX sweep, every visualizer (Sine retired 2026-11-05) gets a version of the
reusable Studio (`ui/studio`, mode registry + adapters) that replaces its builder. The Waveform Studio is the first
adapter and the framework bar; each mode contributes only an adapter (typed schema from the canonical registry,
truthful evaluator on its production logical/render path, fixtures, scene objects, workspaces and instruments), never
a copied shell. The former Bubble scalar-to-range idea is folded in: each adapter picks the right instrument per
control under the design pack's control policy (quiet/peak A/B, real ranges only where a true interval exists), with
unchanged serialized data unless a migration is justified. Accepted looks/behaviour (BTF, presets, timings) must not
change.

- [ ] Finish Waveform Studio acceptance first (section 7.1), then extract any remaining Waveform-shaped assumptions.
- [ ] Waveform's sensitivity (operator, 25 Nov: "does waveform have an equivalent to a sensitivity slider option?").
  It does, as **Input Gain** (`waveform_ribbon_input_gain`, 5-200 %, default 1.0). It scales the PCM
  before every raw lane Waveform reads (`widgets/spotify_visualizer/bar_computation.py:1085-1089`). The shared
  Sensitivity, Use Recommended Sensitivity and noise-floor controls stay retired for Waveform: they sit after its
  fixed-scale lanes and never reach its frame (`core/settings/visualizer_mode_registry.py:479-484`).
  Input Gain is already offered in Settings' Technical group and in the Studio's Reactivity workspace, Technical
  group (`ui/studio/waveform_adapter.py:180-295`), and the presets carry their own values. Pulse Strength (`bend`)
  and Carrier Height size the response and the drawing, not what the mode hears. Left to do:
  - [ ] Lead, D1 Studio run (1B.14 harness): confirm Input Gain shows and acts live in Waveform's Studio. If it is
    buried (Technical is the last group), move it into the Reaction section's head through the spec owner
    (`core/settings/visualizer_mode_settings.py`) and label it "Sensitivity (Input Gain)". Keep the key and every
    preset's stored value. Never add a second gain stage.
- [ ] Adapters in order of authoring pain (Extruded Bubble, Bubble, Spectrum/Rainbow Ghost, Extruded Spectrum and Neon
  Lake (`shockwave_grid`) built, Spline Curve (`devcurve`) and Oscilloscope built below):
  - [ ] Neon Lake awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/shockwave_grid/studio/20261107_studio/`, Presets 1 and 3): recorded engine
    answers like Spectrum, the shared framed camera, no wallpaper; its terrain is painted with the Studio's shared
    brush (evidence `.artifacts/evidence/studio/completion/20261106_completion/brush/`; the retired Settings editor's
    3/4 view Sun / Moon drag is now Position X / Y / Z only).
  - [ ] Extruded Spectrum awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/extruded_spectrum/studio/20261107_studio/`); its cast-shadow rows stay out of the
    Studio while they are unavailable (`EXTRUDED_CAST_SHADOW_AVAILABLE`).
  - [ ] Spectrum awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/spectrum/studio/20261105_studio/`).
  - [~] Lead review of the rendered Settings pages (the real SettingsDialog, off-screen), one sentence per mode:
    every mode's Settings body is now the preset row and the Studio launcher (operator 6 Nov: migrate fully once
    parity+ is proven; `tests/test_visualizer_studio_parity.py`).

**Spline Curve Studio: awaiting the lead's acceptance review**

`ui/studio/devcurve_adapter.py`, registered; Spline Curve's preset row shows Open Studio and no Edit Preset. Evidence
`.artifacts/evidence/visualizers/devcurve/studio/20261107_studio/` (two presets, on Rag Doll and on Human: every
workspace with the live traces, plus the node rows).

- [~] Lead review on the rendered Studio frames: the per-layer Body / Accent / Swell traces as the way to read the
  reworked reactivity.
- [~] Lead review on the rendered Studio frames: the Layers workspace (one panel per layer).

Whether the Audio Analysis group earns its place is a decision in section 2: it is re-analysed from PCM through the
production DSP, every offered control moves Spline Curve's frame; AGC Strength and Output Lift read nothing and are
now hidden (`Docs/Reference/Visualizer_Reference.md` -> Audio Analysis controls per mode).

**Oscilloscope Studio: awaiting the lead's acceptance review**

`ui/studio/oscilloscope_adapter.py`, registered. Evidence `.artifacts/evidence/oscilloscope/studio/` (two presets, on
Human and on Rag Doll: every workspace with the live traces). Recorded engine answers with the
capture history recorded by identity (binary sidecar; `Docs/Reference/Visualizer_Studio.md` section 3).

- [~] Lead review on the rendered Studio frames: Level / Afterglow / Ghosts / Flare / Drive / Tone as the way to
  read the beam.
- [~] Lead review on the rendered Studio frames: the three workspaces.

Whether the Audio Analysis group earns its place is a decision in section 2: it is re-analysed from PCM through the
production DSP, every offered control moves Flare and Drive, and Bar Count, Block Size and Input Gain also move Tone
(the trace itself is the raw capture, but the beam's reactions are not; `Docs/Reference/Visualizer_Reference.md` ->
Audio Analysis controls per mode).

**Open Studio and Save To (Edit Preset's replacement)**

Contract: `Docs/Reference/Visualizer_Studio.md` section 4 (Open Studio and the confirmed Save To <Preset>).

- [~] Lead review on a render of the real SettingsDialog (off-screen): Open Studio's place in the preset row.
- [~] Lead review on a render of the real SettingsDialog with its popup patched: the Save To flow.

**Operator side requests (6 Nov, "important eventually"; queue after the running work)**

- [ ] **Waveform travel speed:** History Speed (`flow_speed`, 0.8-2.4, Flow bucket) and Pulse Speed exist but the
  operator did not find them, and there is no travel-speed reactivity (after the adaptive rework; same owner).
  - [ ] Make them findable (name / workspace / tooltip).
  - [ ] Consider a quiet -> peak History Speed under the flow rule: music pushes history faster, smoothly; knot spacing
    and the anchored ends stay continuous.
- [ ] **Studio clips are seamless loops, awaiting the lead's review of the wrap.** The Studio plays no
  sound: the clips are the capture stream the analysis reads, so the check is the music-reactive picture across the
  wrap. Contract `Docs/Reference/Visualizer_Studio.md` section 3 "Studio clips"; evidence
  `.artifacts/evidence/studio/clip_loop/20261106_clip_loop/`. Lead:
  - [~] Review a rendered loop WebP of each of the three clips across the wrap (end of the 13 s timeline): the
    preview should not jump, empty, or re-start its motion.
  - [ ] Rag Doll has no steady beat, so its seam is the least certain: judge it first.
  - [ ] The clips now start and end mid-song at the loop points chosen (Human and Growing Pains on their groove), not
    at the earlier quiet-to-hot windows. Whether the quiet-to-hot arc matters more than the seam is a decision in
    section 2.

**Studio chrome: Awaiting Validation**

Active material work is section 1A, item 1.7; rounded native corners remain open at item 1.9. Contract:
`Docs/Reference/Visualizer_Studio.md` (Chrome and theme). Off-screen Studio evidence cannot establish native DWM
composition; preview-overlay backing stays cheap and scene colours stay independent of chrome.

- [~] Studio run on D1 (1B.14 harness), lead review of grabbed frames: the shared semantic material on panels,
  workspace tabs, section headers, tools and instrument wells.
- [~] Same run, driven by messages: native snap/resize/maximise.
- [~] Same run on a light theme: light-theme shadows.

**Studio drag lag: awaiting the lead's drag check**

Contract: `Docs/Reference/Visualizer_Studio.md` "Drags are batched" (per move 56 ms -> 0.07 ms on Waveform).

- [~] Studio run on D1 (1B.14 harness), drags posted by messages with `tools/studio_drag_profile.py`: the feel of
  drags (per move on the 0.07 ms scale of the evidence above).

**UI frozen after closing a Studio, recovered by itself (operator 6 Nov 21:56, Extruded Bubble, Wine Ice Acrylic):
owner found in source, awaiting a field log**

Not reproducible offscreen. The incident, its cause and the remedy are in `Docs/Reference/Visualizer_Studio.md`
section 4 ("Repaint at the reveal").

- [ ] Open until a field log shows a paint right after the reveal and `first Paint after the first input` within a
  frame or two (the `[STUDIO] after reveal` lines, `presence.RevealWatch`, one-shot, removed at the first input to
  Settings, name which window Windows sent the clicks to and the state at each step; "repaint since reveal: none" is
  the takes-input-but-never-repaints signature).
- [ ] Acceptance needs the operator's field log plus a fix proven on the real SettingsDialog path, never a stand-in
  only. If the lines show another owner, fix that owner from them.

**Camera reset on every edit and the exit double flicker (operator 8 Nov): awaiting the lead's D1 run**

Contract: `Docs/Reference/Visualizer_Studio.md` section 4 ("One transition out" and the camera round trip).

- [~] Studio run on D1 (1B.14 harness), lead review of grabbed frames: orbit, then drag sliders (the view stays).
- [~] Same run: close the Studio by every path (one clean change to Settings, no swap).

**Per-session memory growth in the Studio (side defect; the clip caches ruled out)**

Process memory grows about 1-3 MB per offscreen Extruded Bubble session after an ~85 MB warm-up over the first 4
sessions, but the series swings by +-70 MB run to run (main and branch alike); tracemalloc sees only ~55 kB of Python
growth per session, and the clip caches are ruled out and bounded. What grows is native (Qt Quick / GL driver heaps).

- [ ] A native heap comparison (UMDH or VMMap) across 30 sessions; bar: a trend, not run-to-run noise, before any
  fix.

**Slider drags let go mid-motion (operator 6 Nov): awaiting the lead's drag check**

Contract: `Docs/Reference/Visualizer_Studio.md` "Drags are batched"; guard `tests/test_studio_drag_coalescing.py`.

- [~] Studio run on D1 (1B.14 harness), a drag with a vertical wobble posted by messages: a slider drag holds
  through a wobble on every mode.

**No automatic switch to Custom (operator 6 Nov): awaiting the lead's review**

Spec: `Docs/Reference/Visualizer_Studio.md` section 4 "Canonical save"; tests
`tests/test_studio_preset_row_and_save_to_preset.py`.

- [~] Lead review of a grabbed frame (D1 run, 1B.14 harness): the prompt's wording and buttons over a real Studio.

**Neon Lake: drag the Sun/Moon in the Studio preview**

- [ ] The Sun/Moon is placed with Position X/Y/Z only (the retired Settings terrain section's 3/4 view had a
  drag). Give the Studio preview a direct drag for it: the same pick
  through the production camera as the terrain brush, one undoable commit on release.

**Lead review: the Studio terrain brush**

Brush button or B in the viewport toolbar; Raise, Lower, Flatten, Water; left-drag paints, right/middle drag pans.
Evidence `.artifacts/evidence/studio/completion/20261106_completion/brush/`.

- [~] Studio run on D1 (1B.14 harness), strokes posted by messages, lead review of grabbed frames: the terrain brush
  in the Studio.

## Backlog (parked; agents are not briefed on this section; the lead promotes an item back by plan box)

- [ ] N5.6 audit lows: per-family bank sizes (about 41 MB per arena today; needs a new
  `native/core/src/geometry_arena.h` layout); release the arena on the worker path while EB isn't the active mode;
  fade the drift out on a failed compute key instead of holding it; name `core/threading/listener_threads.py` as a
  sanctioned ThreadManager exception in the threading guardrail, or fold it into ThreadManager.
- [ ] Dead `rendering/quick/scene3d` code that transitions no longer use (PhotoEnvironment, MotionTrails, the trails
  code; the visualizers still use them until their flip): check each use, then delete what nothing reads.
- [ ] Cold OpenGL driver shader cache (lead, 28 Nov): the driver's own first-use compile, once per machine or driver
  update, is not covered by the warmer; a warmer that draws once per pipeline with matching state would cover it.
  Proof needs a cleared driver cache.

### Bubble conditional optimisation gate (the N5.1 Bubble box keeps a pointer)

  - [ ] **N5.1 Bubble conditional optimisation gate (operator, 16 Nov; AFTER accepted native OpenGL/Vulkan parity
    and the per-pass cost check; section 1's Order, step 8):** recorded music now allows controlled, bounded
    performance-only optimisation without assuming that Bubble's calculations are the cause of any observed GPU
    utilisation. First name the measured Bubble-owned GPU pass, CPU/GIL, transfer or allocation problem and its
    baseline; if nothing significant is attributable to Bubble, record a no-change result and close the gate.
    Do NOT speculatively optimise the old Python/OpenGL renderer being retired, retune motion or response, or
    rewrite the 110-body shader on theoretical complexity alone. The relevant owner is the accepted native path,
    or the surviving Python logical simulation where that owner is independently shown to be costly.
    - [ ] **Baseline before editing:** freeze two *fully resolved* independent settings cases from the accepted
      curated **Preset 1 (Deep Sea Abyss)** and **Preset 2 (Going Down)**. Keep the existing
      `tests/fixtures/visualizer_frozen_settings/bubble.json` and its consumers intact; it has Preset 1-like
      values but must be checked against the entire current resolved profile before being called exact.
      Create an immutable versioned Preset 2 fixture, with SHA-256 for both frozen files and resolved models.
      Preserve the pre-change acceptance and commit/fixture provenance. Never resolve from the mutable Studio
      state on each run or regenerate baselines from the candidate implementation.
    - [ ] **Music/event matrix:** normally replay ALL FOUR existing ~60-second schema-2 operator takes with PCM
      histories, typed events and onsets: `nightsolong_acousticsoft1`,
      `ragdoll_quiet_intro_loud_end1`, `human_heavy1`, `anything_mixed2`, under EACH frozen preset
      (eight full replay cases, approximately 43,200 ticks at 90 Hz). THREE full, distinct recordings
      are the absolute minimum only if one is unavailable and the lead explicitly accepts a documented
      reason. Validate file SHA-256, actual span and event/onset completeness rather than assuming a filename
      proves 60 seconds. Do not use a short excerpt, older schema-1 clip or synthetic input as a substitute.
      Extend existing `tools/visualizer_replay/bubble_parity.py` narrowly for two immutable profiles while
      retaining its four default clips, per-frame hashes, first difference, and negative controls.
      Use configured Bubble-band PCM reanalysis for an audio-analysis/input optimisation, not merely the
      recorder's Sphere-profile post-DSP bands.
    - [ ] **Exact logical fidelity:** pin seed/timebase/inputs/event consumption and compare the complete
      canonical bytes at EVERY frame: published logical frame, identity-preserving physics, reactive event
      consequences, Quick snapshot and renderer payload. Zero differing frames, timestamps, values or event
      order; even a float last-bit change rejects an output-preserving optimisation. A deliberately perturbed
      float and a late/missing one-shot event must fail the gate. Byte-parity is about computed results,
      not proof of on-monitor latency. If the change affects shaders/passes, also retain N5.1's approved
      Python/native OpenGL and Vulkan/OpenGL pixel oracles; same-device raw RGBA equality where repeatable,
      otherwise the existing D12 pixel bounds without silently widening tolerance.
    - [ ] **Independent speed and reactivity proof:** paired measurements of the named CPU/GIL owner or native
      GPU pass at 2560x1440 and 4K, ambience on/off, GPU median/p90, frame latency p95/p99, resource
      lifetime/dormancy, source/snapshot age, authored ~90 Hz cadence, event-to-visible attack, loud/quiet
      elasticity and motion/ghost/tail feel on the installed system (including mixed-display load).
      Retain the 240-frame ambience-off empty-pass control below. No slowdown, timing regression or
      fidelity alteration may be excused by matching offline hashes. Lead/operator acceptance or revert;
      one bounded candidate at a time, then return to the native migration ladder. BTF §24 binds.

### Oscilloscope parity and offers (moved from N5.1 Oscilloscope; operator 21 Nov: the mode is reworked after the flip, no 1:1 polish)

- [ ] Rule (a) for the Choice offers passes 14 of 15 runs; the one miss is nightsolong `oscilloscope_audio_block_size=0`
  input 1388 (two diagonally touching 2-level pixels in the beam's edge; the lead decides whether it is a class).
  Rule (b) over the three 60 s takes fails `VULKAN_RULE_B` on isolated edge pixels of 2-6 levels (shape A: saturated
  core or glow fringe, the composite's dither over float16 bloom; shape B: one pixel held for hundreds of frames,
  human_heavy1 a (370, 251) and nightsolong b (264, 208); a root cause of B is the open question); no bound is widened.
  Rule (b) for the offers is not run: the stream player's windows do not reproduce its continuous frames for the
  Oscilloscope (a window with warm-up 299 never converges; the player or publish-history state is suspect;
  `coverage_windows.WARMUP_INPUTS["oscilloscope"]` is 0, unproved). Repro: `native_stream_player.py --deliveries
  D:/Temp/Scratch/SRPSS/fast_proof/deliveries/oscilloscope_human_heavy1_a --apis opengl --windows <one window [300, 310],
  warmup_inputs 299> --against n5_1_oscilloscope/20261121_rule_b_60s_human_heavy1_a/native_stream_player.json`.
  Evidence: `n5_1_oscilloscope/20261121_owner_offers_<take>/`, `20261121_offer_windows/`,
  `20261121_rule_b_60s_<take>_<a|b>/` (`classify_rule_b.json`, crop sheets), `20261121_layer_p_summary/summary.json`,
  `20261121_warmup_probe_*`, `20261121_windows_against_full_human_heavy1_a/`. Figures per take are in those folders.

### Native core leftovers (N2.2 to N5.7c; item 8b keeps one verdict line each)

- [ ] N2.2 leftovers (proved; `native/core/python/host_check.py`; lifecycle facts J1 to J4 in
  `Native_Core_N06_N07_Qt_Facts.md`):
  - [ ] The hidden host's Qt Quick target keeps its contents between frames (defect B). A hidden host with
    transparent content must clear what Qt Quick does not cover; decide that when the first such host exists.
- [ ] N2.4 leftovers (proved; `native/core/python/composite_check.py`):
  - [ ] The Glass card material on the native composite; its contract read once Glass's own native path exists.
    When the card material moves to the core, its grain takes an integer hash exact on every backend (today 2 frosted
    pixels sit 12 levels apart on Vulkan where the float hash's `fract` wraps near 1.0; accepted 14 Nov).
- [ ] N2.5 leftovers (Spectrum):
  - [ ] The two-block split (port rule (g)'s preferred shape): a settings block packed on change and a frame block
    per frame, removing the 980 to 995 Python calls a frame on the OpenGL path; OpenGL bit-identical at the
    widened run set. With audit M3: `spectrum_settings_values` and `QuickSpectrumRenderer.render` share one
    settings owner (today the guard compares one frozen setup).
  - [ ] Audit lows: L6 the native pipeline joins the gradual warm-up (`renderer_prepared` is True at once on the
    native route, `item.py:316-323`); L8 the destruction barrier sees the native objects.
  - [ ] Side defect (R-214's sibling, low): the activation deadline's fading-out phase has no slow-but-alive
    extension (cancels the switch after 6 s; only reached at about 270 ms a frame). Same rule as R-214 when the
    owner is next touched.
  - Surface format: RGBA8 (RGBA16F gave rule (a) no gain at twice the memory; quad alignment fixed it).
    `surface_format` stays a harness-only switch.
- [ ] N2.9 leftovers (generic mode content: README "How a new mode is built", decision D12):
  - [ ] Samplers are a primitive (N4.a): Bubble's `u_ambient_texture` (binding 0, the water-decoration underlay)
    and `u_ambient_light` (binding 1, the particles' linear light), both from Bubble's offscreen ambient render.
- [ ] N2.8 leftovers (Spectrum rehearsal, rule (f)):
  - [ ] With no admitted mode renderable on the backend (before N2.5), the Visualizer card shows as a thin empty
    purple frame beside Spotify. Find its owner and decide: a card with nothing to draw fades out, never sits as an
    empty frame. OpenGL unchanged.
- [ ] N3.8 leftovers (the async job service, D9 "As built (N3.8)"; OpenGL stays in-frame by design):
  - [ ] D8 row 3's gate (the contention measurement under a heavy Visualizer frame, the one limit of N0.7's proof,
    D9 point 2): p99 frame time and late frames across image changes with a Visualizer running, async against
    in-frame (Vulkan only; OpenGL runs in-frame).
  - [ ] D9 point 2, consumer (b), the warm-up class: warm-up jobs run on this service, scheduled with N3.6's
    gradual warm-up (one unit per spaced frame). Transition preparation (consumer (a)) is N5.2g's.
- [ ] N5.7b leftovers (the native backdrop pyramid, D7 "as built (N5.7b)"):
  - [ ] The slower-device fallback (D7 point 3's minimum build interval) is not built; Vulkan follows every layer frame.
- [ ] N5.2a leftovers (the seven transitions drawn on Vulkan from their own product fragments):
  - [ ] The first frame's pipeline build cost when a run switches program, and the 4K cost (not measured).
  - [ ] Side defect (C++): the core refusing a still for "no card" draws black silently and `content_status`
    reports no failure, so the layer's fade-out on failure would not trigger; report it and fail closed.
### Test-failure triage (19 Nov)

- [ ] Migrate `tests/test_visualizer_viewport_scaling_contracts.py::RetainedPresentationCoherenceTests::test_geometry_mismatch_keeps_last_valid_visualizer_pixels`
  from retired `item.py` source-string assumptions to the actual `native_route.sync`/bridge behavior. It fails on
  the pre-existing native migration, not Bubble's outline projection. Evidence:
  `.artifacts/handover/reactivity_windows/bubble_border_tests.log`. Do not restore dead item code to satisfy it.

- [ ] **Combined Qt test cleanup/isolation** (2 Dec): the exit-pointer test saw 27 other test-created windows when
  combined with Visualizer fixtures (`.artifacts/handover/reactivity_windows/freeform_pointer_gate.log`). Attribute
  fixture retirement/global window-count assumptions before changing tests; this is not a product verdict. Its
  native-capture/visible fixtures remain excluded from hidden-only gates; do not rerun them without suitable scope.

Investigate on real Qt before changing anything; none is proof of a production defect or licence to retune visuals,
relax thresholds or wake the dormant native worker. The runner now balances 32 historical-duration batches, two
child processes, one GPU/Qt Quick lane; read the last `batch_NN.log` node name before blaming a test. A Windows
timeout dump (`.dmp`) can hold process memory: inspect before sharing. GPU scheduling is not a cross-worktree lock.

- [ ] `tests/test_settings_input_foreground.py`: both `test_input_roles_follow_current_semantics_across_live_theme_changes`
  cases fail; an explicit `control.input.text` colour does not reach `QPalette.Text` (a Qt stylesheet precedence issue is
  plausible; one QLineEdit has its own background-only stylesheet). Prove the displayed colour for QLineEdit, QSpinBox
  and QComboBox before touching shared theme code.
- [ ] `tests/test_visualizer_card_clip_contract.py`: `glass` cases fail at 1.0x and 1.25x (Spline Curve, Neon Lake,
  Extruded Bubble); it also timed out at `extruded_bubble-glass-1.25`. Check stale QSB binaries first
  (`tools/regen_qrc.py --shaders --check`), then compare captured pixels and clip ancestry; no shader or bound change
  without that proof.
- [ ] `tests/test_neon_lake_studio.py` (timeout in `test_engine_owned_edits_change_the_engine_answers_negative_control`),
  `tests/test_studio_drag_io_churn.py` (the `shockwave_grid` case of
  `test_no_drag_instrument_writes_while_moving_and_each_release_commits_once`) and
  `tests/test_visualizer_owner_render_parity.py` (the `extruded_spectrum` worker-path case): 160 s isolated timeouts,
  not proven deadlocks; collect the last-test log, faulthandler output and a dump, isolate the parametrization, no
  broad worker rewrite, native worker stays dormant.
- [ ] `tests/unit/test_policy_compliance.py::TestThreadingPolicyCompliance::test_no_raw_threading_in_production_code`
  flags the named daemon wake-listener thread in `core/visualizer_engine/packet_mailbox.py`. Decide whether it is a
  permitted mechanism or a real policy violation (see the Backlog's N5.6 audit lows: `listener_threads.py`) before
  exempting or refactoring it.

## Operator execution and evidence rules

Keep details and evidence at their focused owner, this checklist actionable, and `Index.md` / `Spec.md` navigation current.
No memory updates without an explicit request.

####################
ADDITION & SIDE QUEST BOX
Never Remove This Box. Restore It If Removed. Only Remove Contents As you place them in the active plan as real live checklist targets.
####################
Reactivity Issues:
General Issues:
###################
