# Step 13. Studio latency and frame correctness

[Return to the live plan](../../Current_Plan.md) · Temporary checklist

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
  - [ ] Trace the two non-replay gaps (1,695 and 1,735 ms in the longer-dwell run) at Studio open and clip
    readiness against the GUI stall stacks. Separate initial render, clip arrival and pending Settings work.
  - [ ] Settings' open is unchanged at 1.8 s to full visibility despite the warm-up's idle reads (the theme catalog
    was 0.41 s in the dialog's constructor, `ui/settings_theme_catalog.py:203`; the Visualizers tab's build 0.37 s,
    `ui/tabs/visualizers_tab.py:224`): attribute what still runs before the reveal.
  - [ ] Each Studio commit, 0.25-0.27 s: the settings snapshot's hydration reads (`visualizers_tab.py:534` through
    `settings_link.snapshot`) and the save's store publication (`core/settings/settings_manager.py:1579-1595`),
    measured per call, then cut where they repeat.
    - [ ] Remove duplicate section normalization through the existing SettingsManager memo. Private Custom
      probe saw the identical input twice in 5/5 commits and paired reuse measured 88 → 59 ms without the
      engine graph (`.artifacts/evidence/studio/commit/20261212_attribution/`). Verify independent copies,
      catalogue invalidation, presets, notices and revision parity. Repeat paired timing and measure live separately.
  - [ ] Side question (lead, 12 Dec): Settings run as its own process (`/c`) never requests 1 ms timer resolution
    (only RUN does, `main.py`), so its Studio preview's frame requests (Qt Quick's 5 ms update timer) may fire on
    15.6 ms ticks. The 13.2t harness opens the Studio inside the saver, so this is unmeasured: measure the preview's
    swap gaps in a hidden standalone Settings Studio session before any change; a fix shares `main.py`'s request
    and opt-out.
  - [ ] Reproduce oversized Copy Frame after a larger display attaches. The Studio viewport is a separate route.
    In `rendering/quick/visualizer/native_capture.py`, recheck screen bounds only on a size miss. Grow the retained
    host only for a supported new extent at idle. Preserve the high-water dimensions, reuse at smaller sizes and
    refuse invalid oversize requests. Guard residents and busy captures before any teardown. Verify old scene
    retirement, real draw/readback and a second capture on the new host in `tests/test_studio_native_preview.py`.
