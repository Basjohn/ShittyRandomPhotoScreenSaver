# Step 13. Studio latency and frame correctness

[Return to the live plan](../../Current_Plan.md) · Temporary checklist

## Summary

The temporary checklist for step 13, Studio latency and frame correctness. It opens with a regression where Studio
replays while playing leave the preview frozen, to be bisected and fixed at the owner while the tests stay. The rest
repeats the hidden Display 1 recipe under recorded load and attributes the replay cost, the open and commit gaps and
Settings' open time. A standalone Settings preview cadence measurement is on hold at the operator's request.

## Index

- [Scope and status](#scope-and-status)

## Scope and status

- [ ] **Side defect (13 Dec full suite, reproduced alone): Studio replays while playing regressed.**
  `tests/test_studio_change_while_playing.py` fails for all six modes ("the preview was still frozen after 275
  frames": a re-analysed clip landing 6 s into a pass leaves the preview frozen past the lead-in bound), and
  `tests/test_waveform_studio_replay_budget.py` fails twice (under a budget a commit no longer shows live frames before
  the exact replay lands; a gesture release no longer keeps the last live frame). The product regressed or the tests'
  drive did: candidates since 12 Dec include `3bd19108f` (recordings discovered once per mode session), `f4bfc5b7a`
  and `68120d7e5`. Bisect on a detached checkout (never a worktree with a junction), fix at the owner; the tests stay.
- [ ] 13.2t. Repeat the same hidden D1 recipe under recorded load. Compare against
  `.artifacts/evidence/studio/harness/20261212_s132t_calm_*`. Measure open to visible (1.8 s), first frame (0.75 s),
  worst preview gap (0.8 s), and stalls (10–12). Preserve frame-budgeted replay and background warm-up.
  Follow [Studio preview rules](../Reference/Visualizer_Studio.md) and `tests/test_studio_preview_pacing.py`.
  - [ ] Reduce exact Waveform dynamic replay cost. In `.artifacts/evidence/studio/harness/20261212_material_replay_3`
    (hidden D1, 4K, 150%, dwell 4.5 s, existing load, sampled GPU 67–75% at 1275–1290 MHz during the run),
    Pulse Speed 12 → 8 took 47 evaluation frames (1,896 ms) with a 1,826 ms preview gap. Separate GUI wait
    from active stepping. Profile the remaining burst, surge and floor costs on recorded inputs. Preserve every
    stateful snapshot. Skipping intermediates changed 2,567 packet bytes, particles and floor state
    (`.artifacts/evidence/studio/replay/20261212_snapshot_consumers/`). Compare first feedback and convergence.
    Use `20261212_material_replay_2` (2.5 s dwell) for overlapping edits. Keep the same logical answers.
    The new `20261212_pulse_remeasure` receipt (same harness directory, 4K, 150%, 4.5 s dwell, frozen
    profile, GPU spots 78% at 1770 MHz and 83–86% at 1260 MHz) shows a 2,145 ms gap and 2,212 ms
    replay over 59 evaluation frames. Studio drew at 1,837 ms, reached full visibility at 2,841 ms,
    Settings at 2,083 ms, with 13 stall reports. The profile source and load differed. Compare only
    after matching the starting value, profile, screenshot workload and clocks via `plan.json`.
  - [ ] Trace the two non-replay gaps (1,695 and 1,735 ms in the longer-dwell run) at Studio open and clip
    readiness against the GUI stall stacks. Separate initial render, clip arrival and pending Settings work.
  - [ ] Settings' open is unchanged at 1.8 s to full visibility despite the warm-up's idle reads (the theme catalog
    was 0.41 s in the dialog's constructor, `ui/settings_theme_catalog.py:203`; the Visualizers tab's build 0.37 s,
    `ui/tabs/visualizers_tab.py:224`): attribute what still runs before the reveal.
  - [ ] If commit blocking recurs, instrument the historical 250–270 ms commit inside the engine session.
    The new Pulse event to log took ~66 ms including dispatch and logging. That interval cannot isolate
    subscribers or prove first feedback. Attribute
    `settings_link.snapshot` hydration, Custom writes and each Settings subscriber separately against
    the same Pulse Speed edit. A private-profile control without subscribers took 66.71 → 45.10 ms
    after removing the second normalization (12 interleaved pairs, identical notices and revision counts,
    `.artifacts/evidence/studio/commit/20261212_prepared/`). Require live timing before claiming that gain.
  - [ ] **On hold by operator request.** Measure standalone Settings preview cadence only on resumption. Only RUN
    requests 1 ms timer resolution in `main.py`. The Studio harness runs under `/s` and the drag profiler manually pumps
    frames. Neither establishes whether standalone `/c` swaps fall to 15.6 ms ticks.
    - [ ] Arm the real Settings dialog on CONFIG show in a fresh child with an isolated frozen profile.
      Use `tools/hidden_window_region.py` before show, focus suppression and the parent visibility
      watchdog. Reuse the OPEN STUDIO route and timestamp `frameSwapped` at emission during active preview
      without screenshot overhead. Compare
      matched `/c` and `/s` runs with load, clocks, timer request and invisible-process opt-out results.
      Only share RUN's timer lifecycle if the paired control shows a gain. Verify release at close.
