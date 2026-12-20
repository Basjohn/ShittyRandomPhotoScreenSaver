# Verify persistence, hygiene and load findings

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for persistence, hygiene and load findings. It holds the remaining Settings persistence audits
and validation, a set of tooling and baseline clean-ups (one finished document to cut, Linux smoke diagnostics, a
re-baseline after the Qt bump), replacing preset-dependent tests with synthetic fixtures, the one root-cause box for
state leaking between tests, and follow-ups from the 11 Nov load session. The boxes own the status.

## Index

- [Item 6. Hygiene](#item-6-hygiene)
  - [Settings persistence: remaining defects and validation](#settings-persistence-remaining-defects-and-validation)
  - [Other hygiene](#other-hygiene)
- [Item 7. Load session of 11 Nov (run; figures in `Docs/Reference/Benchmarks.md`,
  "Load…](#item-7-load-session-of-11-nov-run-figures-in-docsreferencebenchmarksmd-load-session-11-nov)
- [Item 8. §8 Accepted-mode follow-ups](#item-8-8-accepted-mode-follow-ups)

### Item 6. Hygiene

#### Settings persistence: remaining defects and validation

- Current authority, owner split, migration/recovery and regression bar:
  `Docs/Architecture/Settings_Bucket_Persistence_Contract.md`. Storage and camera-save implementation are not a new
  build queue. Preserve `SettingsManager -> JsonSettingsStore -> OrderedSettingsPersistence`, authored values and the
  scoped Studio/view notice path. Same-value writes remain no-ops.
- [ ] Measure the Visualizers tab's change-set lock scope before changing it; determine whether expensive work inside
  the save causes a GUI stall. Preserve one transaction and exact notifications.
- [ ] Attribute the reported 92–191 ms Neon Lake Studio orbit-move gaps (not release) using existing diagnostics;
  change an owner only after a current reproduction. Do not retune music response.
- [ ] Classify recorded precise-timer, off-GUI `QOffscreenSurface`, close-time `QRhiGles2` and `--noupdates` FEEDS
  discovery warnings against current owners/logs; retain genuine defects with their smallest reproduction.
- [ ] Inventory Studio edit/commit frequency and whether a commit unnecessarily rewrites the Custom cache; use a
  representative test-owned profile and existing write counters, not mutable operator presets.
- [ ] Trace callers that round-trip `get("display")` against stored `display.*` leaves. Reproduce a changed
  route/backend before treating the historical default-return observation as a product defect.
- [ ] Finish the bounded source audit of direct settings-file readers, `visualizer_presets.py` and
  `set_spotify_visualizer_settings` callers against the current owner-file/notification contract. Prior technical-key
  routing proof did not inspect every such reader; do not infer whole-caller acceptance.
- [ ] The remaining Extruded Spectrum and real-dialog listener/interaction checks, with test-owned settings;
  earlier read-count proof does not establish perceived Studio response.
- [ ] Verify Studio Undo through the real dialog control path where current coverage only calls the save directly.

#### Other hygiene

- [ ] `Docs/Future_Work/Live_Settings_L2_Readiness.md` is finished work that still owns current rules (Contracts, Spec
      and the code cite it). Move those to Contracts and Spec first: the route inventory, the fade and Widget theme
      boundary, "L3-c as built", and the "as built" rules for the observer, the drain, Revert and stored geometry. Check
      hazards D4 (a theme file changed on disk before Settings opens) and D8 (popups that run inside the close) against
      the code. Then cut it to historical work with its measured costs.
- [ ] Retire the stored `devcurve_active_layer`: it marked the layer Spline Curve's old Settings page edited, nothing
  reads it and its Studio row is gone (16 Dec). It is still in the defaults, the settings model, the config applier, the
  mode's spec and the preset files (through the preset repair tool); then drop `NO_ROW` from
  `tests/test_visualizer_studio_parity.py`.
- [ ] Make Linux smoke GL diagnostics readable: `tools/linux_smoke_dist.py` prints only the last 800 characters of
  `glxinfo -B`, cutting off the renderer and sometimes the middle of a line. Both Xvfb builds on 23 Nov passed; their
  logs show implausible virtual VRAM figures (4294848057 MB and 914948 MB). Report the renderer and GL version directly,
  with the full probe retained on failure. Keep the render and settings admission checks.
- [ ] Make live-check monitor rejection actionable. In the 23 Nov Spectrum smoke
  `20261123_native_draw_swap_smoke_custom`, `[VIS_ROUTING]` prints `requested_screen=0` with participating screen 0 but
  rejects the physical binding as unavailable; the report then stops at missing worker publications. Include the
  resolved binding and its rejection reason in the receipt so a routing failure can be distinguished from an admitted
  Visualizer that stopped drawing.
- [ ] Re-baseline after Qt 6.12.1 (admitted: doc sweep decision 9, 12 Nov): `tools/overhead_baseline.py`'s stored
  baselines and the figures in `Docs/Reference/Benchmarks.md` predate the bump (its `surfaces` and `node_path` cases
  went with the Python draw at N5.2h). Run it once on main (lead or Medium
  slot; no load), record new baselines with system usage before the next shared-path comparison. N2.3's Spectrum
  per-frame reads and N1.6's GL-call cuts were measured without a 6.12 baseline: compare Spectrum against the new one.
- [ ] **Replace legacy preset-dependent tests with synthetic fixtures (operator, 23 Nov; cross-suite cleanup,
  independent of the artistic work):** audit existing `tests/`, harnesses and CI for any test that reads
  `presets/visualizer_modes/`, invokes `--preset N`, imports an operator preset for schema/roundtrip/preservation or
  asserts a real preset's name, count, file, key/value, rendered pixel, screenshot or response. Convert to synthetic
  test-owned settings, isolated temporary preset-shaped files and controlled recorded/synthetic audio. **Do not delete
  tests merely to pass**: preserve their real schema/serialization/migration/response contracts with independent
  negative controls. The current `test_3d_curated_preset_ownership.py` and
  `test_foundry_nav_and_eb_postport_20261119.py` deserve inspection, not presumed guilt without reading. Protect the
  operator's mutable files; no auto-repair, no pinning or replacement of curated presets. New Studio integrations must
  not introduce any such test.
- [ ] State that leaks between tests in one process: one root-cause box (lead, 7 and 28 Nov; each test passes alone).
  The seven known cases (a path kept into an earlier `tmp_path`, Widget Theme state, long same-process runs, a Quick
  context-menu pairing) are listed in `Docs/TestSuite.md`, "State that leaks between tests in one process". Find the
  earlier tests that leave process state, give each test its own root and fix it at that owner. Every other copy of this
  defect in the plan is this box.
- [ ] **Run the in-process suite on Vulkan, the default** (18 Dec; operator: "The default back end is Vulkan!!! OGL is
  fallback only.") `tests/conftest.py` asks for OpenGL, so in-process Qt Quick tests exercise the fallback. Naming no
  backend there turned 514 tests in the 243 Qt Quick and native files red: on Vulkan every window needs the native core,
  which no test process starts (`start_quick_backend` after the application), and the GL transition tests need a GL
  process. Start the core once a worker, then let `tests/run_chunked.py` group the files whose subject is the OpenGL
  fallback into OpenGL processes. Done when the suite runs on Vulkan with the fallback's files in their own processes,
  and `conftest.py` names no backend. The same move covers the tools still on OpenGL by name since Vulkan became the
  default (18 Dec), where the subject is not OpenGL itself: the six `tools/qtquick_*_smoke.py` (they show a QQuickWindow
  the core does not host).
  - [ ] **The suite's wall-time review (20 Dec; the last "Done means" part of
        [Vulkan_Tool_Migration](../Guides/Vulkan_Tool_Migration.md)).**
    - Measured: the 20 Dec full suite's batch logs carry no per-test times (only batch elapsed: 73 s to 667 s against
      estimates of about 355 s, wall 5,260 s). `tests/run_chunked.py` now passes `--durations=0 --durations-min=0.5` to
      every batch and writes `durations.json` (every file and test, ranked) into the run folder, printing the ten
      slowest files; `tests/test_run_chunked_durations.py` guards it. The native module of this worktree does not match
      the main checkout's, so only a focused run of 37 candidate files (the slowest-looking by sleep and test count)
      could be timed here: 122 s, and every native-core test in it failed fast, so no wall time of them was seen.
      **The suite-wide table arrives with the lead's next wide gate (`durations.json`); the cuts below are what the
      measured files allowed, nothing more.**
    - Cut: four fixed `qWait(850)` in `tests/test_visualizer_control_hints.py` became the file's bounded `_shown` wait
      (the hint's reveal, up to 4 s): about 2.7 s per run and no longer a load flake. The same assertions follow; the
      negative waits (the hint staying hidden for 600 ms and 3 s) stay fixed, as only elapsed time proves them.
    - Not cut: test_visualizer_replay's three devcurve scenarios (each a different input shape), the reactivity and
      replay clips, and `test_thread_manager.py`'s sleeps (about 5 s in all, each the wait of its own behaviour).
    - Slowest tests seen in the focused run, after (seconds): control hints menu/ctrl 7.7, hover expiry 6.5, Studio
      replay budget undo 2.7, commit 2.3, gesture release 2.2, second edit 2.1, control hints admission 1.7, owner
      render parity long-clip switch 1.9, fullscreen edit spectrum 1.8, devcurve held input 1.6/1.5/1.5, stall sampler
      1.3/1.3/1.1, bubble plateau 1.2, route write cost 1.1/1.0, and the media card 1.0.
    - Measured from the first suite-wide table (20 Dec, `20261220_084131_01938a2b`: wall 4,813 s, timed phases 7,835 s),
      cut and what still proves it (seconds, before to after, one file at a time on this machine):
      `test_native_sdk_fetch.py::test_cli_forwards_explicit_target` 40 to 0.1 (the CLI test left `fetch_upscalers`
      unfaked, a real download: it now fakes it and asserts the target reaches both fetches; the pin selection is
      `test_ffx_shader_permutations.py`); `test_test_suite_durability.py` scan 34 to 12
      (`tools/test_durability_audit.py` walks each AST node once per file, same findings; its detection tests are
      untouched); `test_settings_ac01_residue_retired.py` reachability 36 to 0.8 (one tokenising pass over production
      instead of a regex pass per symbol per file; the same count, the same threshold); `test_quick_shader_packs.py`
      transition-stale 35 to 0.4 (bakes only the edited transition's pack; every pack's currency stays
      `test_every_quick_shader_pack_is_current_and_holds_every_target`); the Studio engine-answer sweeps of Neon Lake 98
      to 23 (143 in the table), and Spectrum, Devcurve, Extruded Spectrum, Oscilloscope and the Spectrum replay-budget
      edit loop together about 400 to 205 for their files (the `decode_each_clip_once` fixture: `engine_answers.extract`
      decoded the whole clip on every call, about 80 % of a 1 s replay; the replay, every key and every assertion are
      unchanged, the frozen frames are shared).
    - Not cut, and why: `test_studio_drag_io_churn` (about 60 s a mode: 426 drives of real frames and release commits;
      fewer moves would trim only the moves, a per-Nth-move write is the thing it catches),
      `test_studio_audio_analysis_response` (the Studio's own convergence pumps, each mode's own proof),
      `test_quick_backend_owner` (real subprocess starts of the Quick backend, the fallback is the subject),
      `test_visualizer_owner_render_parity`, the reactivity hash/digest/L-compare tests, `test_waveform_beads` and
      `test_native_record_identity` (not reviewed yet; the next outliers).
    - Top 20 files after the cuts, from the table with the saved seconds taken off (an estimate until the next wide
      gate): render parity 509, waveform beads 269, native record identity 228, studio change while playing 201,
      quick backend owner 194, drag io churn 185, audio analysis response 179, brush reach 164, audio analysis controls
      144, studio clip loop 130, owner engine worker liveness 130, quick exit routes 103, transition direction labels
      99, waveform fixed response 97, engine live off steady 94, quick shader packs 46, owner engine worker 79, pause
      session renewal 78, owner production path 71, reactivity store 69.
    - Three batches at a time (proposal; the default stays two). The 20 Dec batches add up to 10,362 s: 6,824 s on 20
      ordinary batches and 3,538 s on 12 GPU-exclusive ones (longest single batch 667 s). Two slots over 10,362 s is
      5,181 s, against a wall of 5,260 s, so the packing is already within 2 % and only more slots shorten it. Three
      slots give 3,454 s, but the GPU lane runs one at a time and needs 3,538 s alone: the wall would land near 3,600 s
      (about 28 minutes, 32 % shorter) if each batch kept its speed. The machine has 24 logical processors; per-batch
      speed under three processes is not measured, so this is an upper bound on the gain. The lead's wide gate decides.
  - [ ] The Visualizer Capture Studio (`tools/visualizer_capture_studio.py`, which runs `tools/release_media.py`) fails
        on captures that need Vulkan (operator, 18 Dec: "seems to fail on Vulkan only captures and I think that's
        because of it expect OGL"). First suspects: its renderers run OpenGL, and `expanded_visualizer_evidence.py` and
        `onboarding_preview_foundry.py` are pinned to it by name since 18 Dec, where Vulkan-only features
        (`Needs(VULKAN, off=...)`) turn off. Reproduce with a Vulkan-only look, capture on Vulkan, test the behaviour.
  - [ ] Later, at lower priority (operator, 18 Dec: "very nice ... when appropriate"): an orbit option in the Capture
        Studio's GUI for the modes that have one (the camera's own orbit settings).

- [ ] The AC-13 remainder (`Docs/Reference/Architecture_Checklist.md`).
- [ ] AC-14 and AC-16 (same checklist).
- [ ] The Reddit helper's third-party notices (side defect, 9 Dec): its PyInstaller build writes no Nuitka report, so it
  ships Python, requests, urllib3, certifi (MPL-2.0), idna and charset-normalizer with no notices. Give
  `tools/third_party_notices.py` the helper's own owner source (PyInstaller's analysis TOC), with a refusal test for an
  unowned file; its build proof joins the next build worth making (the [frozen release
  gate](Watchlist.md#frozen-release-gate-operator-scheduled)).

### Item 7. Load session of 11 Nov (run; figures in `Docs/Reference/Benchmarks.md`, "Load session, 11 Nov")

**Context**

- Receipts: `.artifacts/evidence/performance/load_session/20261111_load_session/driver_receipts.json`.

**Open work**

- [ ] Waveform Preset 4 is still over the 8 ms render budget under game60 on the worker (10.4 ms median,
  `reflection` 1.7 and `ribbons` 1.9 ms the largest stages): a P3 input (item 8b, N5.4), not a P2 fault.
- [ ] Side defect, `tools/visualizer_live_check.py`: on the worker run with a Settings round trip the age chain's
  medians are nonsense (`publish_to_swap_ms` and `consumed_age_at_sync_ms` medians about -48,500 ms, p90 sane):
  records from before and after the round trip (a new worker generation, a different clock origin) are mixed.
  Report ages per generation, or only for the steady window before the first round trip as the help text says.
- [ ] Review the uncovered cases in the Watchlist ("Load runs the 11 Nov session did not cover") when admitted.

### Item 8. §8 Accepted-mode follow-ups

- [ ] Complete the Bubble performance-parity check ([Bubble](Bubble.md)).
