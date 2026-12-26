# Verify persistence, hygiene and load findings

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for persistence, hygiene and load findings. It holds the remaining Settings persistence audits
and validation, a set of tooling and baseline clean-ups (one finished document to cut, Linux smoke diagnostics, a
re-baseline after the Qt bump), replacing preset-dependent tests with synthetic fixtures, and follow-ups from the 11 Nov
load session. The boxes own the status.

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

- [ ] Cleaning, when the machine is idle (list of 25 Dec; look first, then delete). *Agents' worktrees:* all merged ones
  are gone (26 Dec); the pictures the operator has not seen lie in main's `.artifacts/evidence/settings/alignment` and
  `.artifacts/evidence/display/slot_preview/20261223_last`. Left: the two of the dropped ice, `aa33b6eefd6bf4bb4` and
  `a895027f0e4436cca` with `aeed89f1f1092a800`, until the ice stands, and `ab4dd8d14db3d1e3c` until the scene is in
  main. *Remote branches:* the eight `origin/worktree-agent-*` of 24 Dec hold nothing main lacks (counted 25 Dec);
  deleting them waits for the operator's word. *Kept:* `smoke-signals-sheets-draft`, `worktree-agent-ac1e7ff3132d7c9ce`
  and its `-smoke`. *Folders:*
  `D:/Temp/Scratch/SRPSS/worktrees/{oldtree,lanterns,agent-a12b4da89f70dccd8,agent-a20ea0d05e62b460b,agent-ac48b7722e77ba154}`,
  `D:/Temp/Scratch/SRPSS/audio_core`, `release/native_spike`, on Debian `~/SRPSS-testing/{health,vulkan}-20261220`. What
  went on 25 Dec, 323 GB, stands in `.artifacts/cleanup/20261225_receipt.json` and `20261225_fast_proof_receipt.json`: a
  path in an older note may lead nowhere.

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
  went with the Python draw at N5.2h, and so did its Visualizer modes, GPU queries and call counts: it measures native
  transitions only, and names the stored files' cases as not comparable; what the core records a frame is counted by
  the core itself since 26 Dec, `Host.work_counts()`). Run it once on main (lead or Workhorse; no
  load), record new baselines with system usage before the next shared-path comparison. N2.3's Spectrum per-frame reads
  and N1.6's GL-call cuts were measured without a 6.12 baseline: compare Spectrum against the new one.
- [ ] **Replace legacy preset-dependent tests with synthetic fixtures (operator, 23 Nov; cross-suite cleanup,
  independent of the artistic work):** audit existing `tests/`, harnesses and CI for any test that reads
  `presets/visualizer_modes/`, invokes `--preset N`, imports an operator preset for schema/roundtrip/preservation or
  asserts a real preset's name, count, file, key/value, rendered pixel, screenshot or response. Convert to synthetic
  test-owned settings, isolated temporary preset-shaped files and controlled recorded/synthetic audio. **Do not delete
  tests merely to pass**: preserve their real schema/serialization/migration/response contracts with independent
  negative controls. The current `test_3d_curated_preset_ownership.py`
  deserves inspection, not presumed guilt without reading. Protect the
  operator's mutable files; no auto-repair, no pinning or replacement of curated presets. New Studio integrations must
  not introduce any such test.
- [ ] **The runner's GPU lane by what a file does, not its name (20 Dec).** `tests/run_chunked.py`'s `_gpu_exclusive`
  picks the one-at-a-time lane by words in the file name: 151 of its 259 files call no drawing API, and 95 files that
  draw (872 s, `test_transition_direction_labels.py` among them) run in the parallel lane. A source scan misses indirect
  drawing (`test_visualizer_owner_render_parity.py`, 473 s). Observe it instead: the process records a file that hosted
  a window, opened a hidden host or made a GL context, and the runner learns the lane from the last run as it learns
  durations, the name rule only for a file never run. Done when the lane follows the observation and a test holds a
  drawing file named otherwise to it.
- [ ] The AC-13 remainder (`Docs/Reference/Architecture_Checklist.md`).
- [ ] AC-14 (same checklist): taken by the full code audit, step 14b of the live plan.
- [ ] The Reddit helper's third-party notices (side defect, 9 Dec): its PyInstaller build writes no Nuitka report, so it
  ships Python, requests, urllib3, certifi (MPL-2.0), idna and charset-normalizer with no notices. Give
  `tools/third_party_notices.py` the helper's own owner source (PyInstaller's analysis TOC), with a refusal test for an
  unowned file; its build proof joins the next build worth making (the [frozen release
  gate](Watchlist.md#frozen-release-gate-operator-scheduled)).

### Item 7. Load session of 11 Nov (run; figures in `Docs/Reference/Benchmarks.md`, "Load session, 11 Nov")

**Context**

- Receipts: `.artifacts/evidence/performance/load_session/20261111_load_session/driver_receipts.json`.

**Open work**

- [ ] Waveform Preset 4 is still over the 8 ms render budget under game60 on the worker (10.4 ms median, `reflection`
  1.7 and `ribbons` 1.9 ms the largest stages): an input to Waveform's native drawing (N5.4), not a fault of the worker.
- [ ] Side defect, `tools/visualizer_live_check.py`: on the worker run with a Settings round trip the age chain's
  medians are nonsense (`publish_to_swap_ms` and `consumed_age_at_sync_ms` medians about -48,500 ms, p90 sane):
  records from before and after the round trip (a new worker generation, a different clock origin) are mixed.
  Report ages per generation, or only for the steady window before the first round trip as the help text says.
- [ ] Review the uncovered cases in the Watchlist ("Load runs the 11 Nov session did not cover") when admitted.

### Item 8. §8 Accepted-mode follow-ups

- [ ] Complete the Bubble performance-parity check ([Bubble](Bubble.md)).
