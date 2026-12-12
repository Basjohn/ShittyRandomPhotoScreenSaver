# Step 13. Studio latency and frame correctness

[Return to the live plan](../../Current_Plan.md) · Temporary checklist

- [ ] 13.2t. Repeat the same hidden D1 recipe under recorded load. Compare against
  `.artifacts/evidence/studio/harness/20261212_s132t_calm_*`. Measure open to visible (1.8 s), first frame (0.75 s),
  worst preview gap (0.8 s), and stalls (10–12). Preserve frame-budgeted replay and background warm-up.
  Follow [Studio preview rules](../Reference/Visualizer_Studio.md) and `tests/test_studio_preview_pacing.py`.
  - [ ] Profile exact Waveform dynamic replay. In `.artifacts/evidence/studio/harness/20261212_material_replay_3`
    (hidden D1, 4K, 150%, dwell 4.5 s, existing load, sampled GPU 67–75% at 1275–1290 MHz during the run),
    Pulse Speed 12 → 8 took 47 evaluation frames (1,896 ms) with a 1,826 ms preview gap. Time the pre-roll,
    checkpoint capture and production step separately. Compare first visible feedback and final exact convergence.
    Use `20261212_material_replay_2` (2.5 s dwell) for overlapping edits. Keep the same logical answers.
  - [ ] Trace the two non-replay gaps (1,695 and 1,735 ms in the longer-dwell run) at Studio open and clip
    readiness against the GUI stall stacks. Separate initial render, clip arrival and pending Settings work.
  - [ ] Settings' open is unchanged at 1.8 s to full visibility despite the warm-up's idle reads (the theme catalog
    was 0.41 s in the dialog's constructor, `ui/settings_theme_catalog.py:203`; the Visualizers tab's build 0.37 s,
    `ui/tabs/visualizers_tab.py:224`): attribute what still runs before the reveal.
  - [ ] Each Studio commit, 0.25-0.27 s: the settings snapshot's hydration reads (`visualizers_tab.py:534` through
    `settings_link.snapshot`) and the save's store publication (`core/settings/settings_manager.py:1579-1595`),
        measured per call, then cut where they repeat.
  - [ ] Side question (lead, 12 Dec): Settings run as its own process (`/c`) never requests 1 ms timer resolution
    (only RUN does, `main.py`), so its Studio preview's frame requests (Qt Quick's 5 ms update timer) may fire on
    15.6 ms ticks. The 13.2t harness opens the Studio inside the saver, so this is unmeasured: measure the preview's
    swap gaps in a hidden standalone Settings Studio session before any change; a fix shares `main.py`'s request
    and opt-out.
  - [ ] The latent refusal: the kept host is sized to the screens at its first capture, so a larger screen attached
    later makes `_canvas_host` refuse ("smaller than the capture"), and the card never renders. Size it to the
    deliberate maximum the product captures, or remake it at idle.
- [~] Rendering parity under load. Keep exact pixel, logical digest, region and frame-count comparisons in
  `test_visualizer_owner_render_parity`. Investigate native readiness in `tools/visualizer_replay/owner_render_parity.py`
  on Waveform and Sphere. Both passed alone. See `logs/pytest_chunked/20261212_095309_f396ecee` batch 15.
  - [ ] Sphere input 3 had matching revision 4 but zero versus one native draw. Trace warm records, prime state and
    drawn bind around render and settle. Check whether timed pipeline creation consumes different inputs.
  - [ ] Separate deterministic pixel comparison from product warm-up timing. With zero unfinished primes,
    Sphere input 1 had 3 versus 4 warm units pending. Use the native diagnostic warm-all policy for paired
    generic-mode pixel replay only. Retain ordinary preparation in timing and unprimed probes, separate Spectrum
    behaviour and the exact frame assertions. Verify both paths with a negative control and retained traces.
