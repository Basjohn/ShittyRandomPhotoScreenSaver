# Verify persistence, hygiene and load findings

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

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
- [ ] The remaining Keep View / Extruded Spectrum and real-dialog listener/interaction checks, with test-owned settings;
  earlier read-count proof does not establish perceived Studio response.
- [ ] Verify Studio Undo through the real dialog control path where current coverage only calls the save directly.

#### Other hygiene

- [ ] Retire the stale agent worktree `agent-a934755428b7824f5` (8 Dec, step 7 rung 3; its branch is in main, no
  journal) with `tools/agent_handover.py --retire`. Its `.artifacts\webp` is a junction to
  `D:\Temp\Scratch\SRPSS\worktrees\agent-a934755428b7824f5\webp`: never remove it by hand.
- [ ] `tools/media_key_matrix_harness.py` waits for an old `[DISPLAY_WIDGET]` window-flag message whose producer has
  been removed. Replace the oracle with the current window-policy evidence and exercise a failing control.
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
- [ ] The AC-13 remainder (`Docs/Reference/Architecture_Checklist.md`).
- [ ] AC-14, AC-15 and AC-16 (same checklist).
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

- [ ] Complete the Bubble performance-parity check in section 8.
