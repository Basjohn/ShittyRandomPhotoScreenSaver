# Verify persistence, hygiene and load findings

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for persistence, hygiene and load findings. It holds the remaining Settings persistence audits
and validation, a set of tooling and baseline clean-ups (Linux smoke diagnostics, a re-baseline after the Qt bump),
replacing preset-dependent tests with synthetic fixtures, and follow-ups from the 11 Nov load session. The boxes own the
status.

## Index

- [Item 6. Hygiene](#item-6-hygiene)
  - [Settings persistence: remaining defects and validation](#settings-persistence-remaining-defects-and-validation)
  - [Beat and voice yardstick](#beat-and-voice-yardstick)
  - [Other hygiene](#other-hygiene)
- [Item 7. Load session of 11 Nov](#item-7-load-session-of-11-nov)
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
- [ ] Finish the bounded source audit of direct settings-file readers and `visualizer_presets.py` against the current
  owner-file/notification contract. Prior technical-key routing proof did not inspect every such reader; do not infer
  whole-caller acceptance.
- [ ] The remaining Extruded Spectrum and real-dialog listener/interaction checks, with test-owned settings;
  earlier read-count proof does not establish perceived Studio response.
- [ ] Verify Studio Undo through the real dialog control path where current coverage only calls the save directly.
- [ ] Side defect, suspected: the Settings dialog's constructor re-activates both themes and the catalogue
  (`ui/settings_dialog.py`) before the session takes its outside-change mark (`engine/settings_session.py`,
  `outside_mark`). A theme file changed on disk since startup then alters what the runtime reads without being noted, so
  the close does not rebuild for it.
- [ ] Side defect: four popups run `exec()` inside the Settings dialog's close while the display runtime keeps running:
  Guided Setup keep/discard (`ui/onboarding/wizard.py`), Arrange apply/discard (`ui/onboarding/arrange.py`), the widget
  route guard (`ui/widget_display_routes.py`) and "no sources" (`ui/settings_dialog.py`).

#### Beat and voice yardstick

- [ ] <a id="beat-yardstick"></a>**A test tool that says whether a mode moves with the beat and with the singer**
  (operator, 2 Jan: "We DEFINITELY want that tool"). Today's stored proofs say that a reaction changed, never whether it
  got better. A tool under `tools/visualizer_replay/`, beside `vocal_tracking.py`; nothing of it runs in the product.
  - **Rules** (operator, 2 Jan). *It is not held against what exists:* no existing visualizer is judged, changed or
    listed as a fault by it, unless the operator asks or there is a genuine defect. *It always states how sure it is:*
    every figure comes with the confidence of its map or voice, how many beats or seconds it counts and what chance
    alone would give; where nobody knows it says so and gives no figure. *Its uses:* new work, such as Concrete Rain's
    Preset 3, and regressions, where a mode is compared with its own earlier self. It is no gate: no test fails on its
    score, no threshold, no list of presets. It never changes reactivity; that stays the operator's.
  - [~] *Made songs first:* kicks, snares, a bass line and a voice at known places. The tool finds what was put there,
    its delay too, and tells the same song moved by half a beat or shuffled from the real one. Nothing it says of real
    music counts before that. It settles whether bass notes count as kicks
    ([the suspicion](../Guides/Visualizer_Reactivity_Authoring.md)).
    `tools/visualizer_replay/beat_yardstick.py`, `beat_songs.py`; proof `tests/test_beat_yardstick.py`. On the made
    songs bass notes do draw kick events: which kind they get depends on the mode's audio settings and on how loud the
    bass is. Audited and corrected 2 Jan (`.artifacts/evidence/visualizers/shared/beat_yardstick/20270102_corrected/`).
  - [ ] *A map for each stored clip,* checked by ear or marks, kept with the local recordings, with its confidence.
    Only stretches that the song bears out are scored; a clip without a beat stays as the test that none is invented.
    Until the tool can score single stretches it refuses a map with a hole in it: that comes with the maps.
    New clips for what is missing: played by hand, 3/4, a tempo change.
  - [~] *Beat:* the share of beats with a visible answer, how late it comes, how much moves between beats.
    Measured, with its chance level and interval, on made songs only (`tests/test_beat_yardstick.py`); how often the
    intervals hold and how small a change is found is counted by `tools/visualizer_replay/beat_yardstick_odds.py`.
  - [ ] *Voice:* measured on the 30 songs whose singer has a track of its own, against the rest of the band. Our own
    voice line is highly confident in 66% of long passages without a singer, so it is no reference. Should it become
    good enough, it is used too, with its confidence.
  - [ ] *First use:* Concrete Rain's Preset 3, when its picture is accepted. The operator gets the figures in plain
        words.
  - [ ] *Night Mode's gain* (operator, 2 Jan): does it pump with the beat, and do hits keep their punch? That is one
    part of [showing that it
    helps](../Future_Work/ShittyMusicPlayer/03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#night-mode-shown).

#### Other hygiene

- [ ] Side defect, old (found 2 January 2027): QML says "Binding loop detected" in Fullscreen Edit for `offsetX`,
  `place` and `offsetFits` of the preset's name and for the title's `drawnHeight` (`ExpandedVisualizerOverlays.qml`), to
  be seen in `tests/test_visualizer_expansion_fullscreen_edit.py` and `tests/test_system_stats_over_fullscreen.py`. The
  pictures are right; each loop costs a second evaluation and hides a real one.

- [ ] Cleaning, when the machine is idle (list of 25 Dec; look first, then delete). *Agents' worktrees:* all merged ones
  are gone (26 Dec); the pictures the operator has not seen lie in main's `.artifacts/evidence/settings/alignment` and
  `.artifacts/evidence/display/slot_preview/20261223_last`. Left: the two of the dropped ice, `aa33b6eefd6bf4bb4` and
  `a895027f0e4436cca` with `aeed89f1f1092a800`, which can go now that the ice is closed (their branches; the worktrees
  are gone). *Remote branches:* the eight `origin/worktree-agent-*` of 24 Dec hold nothing main lacks (counted 25 Dec);
  deleting them waits for the operator's word. *Kept:* `smoke-signals-sheets-draft`, `worktree-agent-ac1e7ff3132d7c9ce`
  and its `-smoke`. *Folders:*
  `D:/Temp/Scratch/SRPSS/worktrees/{oldtree,lanterns,agent-a12b4da89f70dccd8,agent-a20ea0d05e62b460b,agent-ac48b7722e77ba154}`,
  `D:/Temp/Scratch/SRPSS/audio_core`, `release/native_spike`, on Debian `~/SRPSS-testing/{health,vulkan}-20261220`. What
  went on 25 Dec, 323 GB, stands in `.artifacts/cleanup/20261225_receipt.json` and `20261225_fast_proof_receipt.json`: a
  path in an older note may lead nowhere.

- [ ] Make Linux smoke GL diagnostics readable: `tools/linux_smoke_dist.py` prints only the last 800 characters of
  `glxinfo -B`, cutting off the renderer and sometimes the middle of a line. Both Xvfb builds on 23 Nov passed; their
  logs show implausible virtual VRAM figures (4294848057 MB and 914948 MB). Report the renderer and GL version directly,
  with the full probe retained on failure. Keep the render and settings admission checks.
- [ ] Make live-check monitor rejection actionable. In the 23 Nov Spectrum smoke
  `20261123_native_draw_swap_smoke_custom`, `[VIS_ROUTING]` prints `requested_screen=0` with participating screen 0 but
  rejects the physical binding as unavailable; the report then stops at missing worker publications. The line names the
  display the route is bound to. Left: that and its rejection reason in the receipt, so a routing failure can be
  distinguished from an admitted Visualizer that stopped drawing.
- [ ] Re-baseline after Qt 6.12.1 (admitted: doc sweep decision 9, 12 Nov): `tools/overhead_baseline.py`'s stored
  baselines and the figures in `Docs/Historical_Work/Benchmarks_Sessions_2026-11.md` predate the bump. It measures
  native transitions only and names the stored files' cases that are not comparable; what the core records a frame is
  counted by the core itself (`Host.work_counts()`). Run it once on main (the lead or a builder; no load), record new
  baselines with system usage before the next shared-path comparison. A Visualizer's cost comes from
  `tools/visualizer_replay/native_stream_cost.py`, not from this tool.
- [ ] **Replace legacy preset-dependent tests with synthetic fixtures (operator, 23 Nov; cross-suite cleanup,
  independent of the artistic work):** audit existing `tests/`, harnesses and CI for any test that reads
  `presets/visualizer_modes/`, invokes `--preset N`, imports an operator preset for schema/roundtrip/preservation or
  asserts a real preset's name, count, file, key/value, rendered pixel, screenshot or response. Convert to synthetic
  test-owned settings, isolated temporary preset-shaped files and controlled recorded/synthetic audio. **Do not delete
  tests merely to pass**: preserve their real schema/serialization/migration/response contracts with independent
  negative controls. Protect the
  operator's mutable files; no auto-repair, no pinning or replacement of curated presets. New Studio integrations must
  not introduce any such test.
- [ ] <a id="slow-tests"></a>**The slowest tests get faster:** 17 of 1,593 files are a third of a whole run (26 Dec), no
  check dropped. At work since 27 Dec; the list with a proposal for each is part 4 of
  `.artifacts/handover/audits_20261228/tests_and_tools/REPORT.md`. Done from it (29 Dec): the derivative scan (9 s in
  place of 80), and everything that bakes a shader pack to compare it (`tools/shader_bake_memory.py`).
- [ ] The Reddit helper's third-party notices (side defect, 9 Dec): its PyInstaller build writes no Nuitka report, so it
  ships Python, requests, urllib3, certifi (MPL-2.0), idna and charset-normalizer with no notices. Give
  `tools/third_party_notices.py` the helper's own owner source (PyInstaller's analysis TOC), with a refusal test for an
  unowned file; its build proof joins the next build worth making (the [frozen release
  gate](Watchlist.md#frozen-release-gate-operator-scheduled)).

### Item 7. Load session of 11 Nov

**Context**

- Figures: `Docs/Historical_Work/Benchmarks_Sessions_2026-11.md`, "Load session, 11 Nov".
- Receipts: `.artifacts/evidence/performance/load_session/20261111_load_session/driver_receipts.json`.

**Open work**

- [ ] Side defect, `tools/visualizer_live_check.py`: on the worker run with a Settings round trip the age chain's
  medians are nonsense (`publish_to_swap_ms` and `consumed_age_at_sync_ms` medians about -48,500 ms, p90 sane):
  records from before and after the round trip (a new worker generation, a different clock origin) are mixed.
  Report ages per generation, or only for the steady window before the first round trip as the help text says.
- [ ] Review the uncovered cases in the Watchlist ("Load runs the 11 Nov session did not cover") when admitted.

### Item 8. §8 Accepted-mode follow-ups

- [ ] Complete the Bubble performance-parity check ([Layer
  T](NativeModes.md#n5-modes-track-each-box-is-one-port-under-the-port-rule), and the [optimisation
  gate](Parked.md#bubble-conditional-optimisation-gate-the-n51-bubble-box-keeps-a-pointer)).
