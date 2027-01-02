# Step 13. Studio latency and frame correctness

[Return to the live plan](../../Current_Plan.md) · Temporary checklist

## Summary

The temporary checklist for step 13, Studio latency and frame correctness. It repeats the hidden Display 1 recipe under
recorded load and attributes the open and commit gaps and Settings' open time. A standalone Settings
preview cadence measurement is on hold at the operator's request.

## Index

- [Scope and status](#scope-and-status)

## Scope and status

- [ ] 13.2t. Repeat the same hidden D1 recipe under recorded load. Compare against
  `.artifacts/evidence/studio/harness/20261212_s132t_calm_*`. Measure open to visible (1.8 s), first frame (0.75 s),
  worst preview gap (0.8 s), and stalls (10–12). Preserve frame-budgeted replay and background warm-up.
  Follow [Studio preview rules](../Reference/Visualizer_Studio.md) and `tests/test_studio_preview_pacing.py`.
  - [ ] Trace the two non-replay gaps (1,695 and 1,735 ms in the longer-dwell run) at Studio open and clip
    readiness against the GUI stall stacks. Separate initial render, clip arrival and pending Settings work.
  - [ ] Settings' open is unchanged at 1.8 s to full visibility despite the warm-up's idle reads (the theme catalog
    was 0.41 s in the dialog's constructor, `ui/appearance_catalog.py` now; the Visualizers tab's build 0.37 s,
    `ui/tabs/visualizers_tab.py:224`): attribute what still runs before the reveal.
  - [ ] If commit blocking recurs, instrument the historical 250–270 ms commit inside the engine session.
    The new Pulse event to log took ~66 ms including dispatch and logging. That interval cannot isolate
    subscribers or prove first feedback. Attribute
    `settings_link.snapshot` hydration, Custom writes and each Settings subscriber separately against
    the same Pulse Speed edit. A private-profile control without subscribers took 66.71 → 45.10 ms
    after removing the second normalization (12 interleaved pairs, identical notices and revision counts,
    `.artifacts/evidence/studio/commit/20261212_prepared/`). Require live timing before claiming that gain.
  - [ ] **On hold by operator request.** Measure standalone Settings preview cadence only on resumption. Only RUN
    requests 1 ms timer resolution (`engine/app_start.py`, `smooth_timer`). The Studio harness runs under `/s` and the
    drag profiler manually pumps frames. Neither establishes whether standalone `/c` swaps fall to 15.6 ms ticks.
    - [ ] Arm the real Settings dialog on CONFIG show in a fresh child with an isolated frozen profile.
      Use `tools/hidden_window_region.py` before show, focus suppression and the parent visibility
      watchdog. Reuse the OPEN STUDIO route and timestamp `frameSwapped` at emission during active preview
      without screenshot overhead. Compare
      matched `/c` and `/s` runs with load, clocks, timer request and invisible-process opt-out results.
      Only share RUN's timer lifecycle if the paired control shows a gain. Verify release at close.
