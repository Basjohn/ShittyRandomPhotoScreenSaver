# Step 13. Studio latency and frame correctness

[Return to the live plan](../../Current_Plan.md) · Temporary checklist

- [ ] 13.2t. Repeat the same hidden D1 recipe under recorded load. Compare against
  `.artifacts/evidence/studio/harness/20261212_s132t_calm_*`. Measure open to visible (1.8 s), first frame (0.75 s),
  worst preview gap (0.8 s), and stalls (10–12). Preserve frame-budgeted replay and background warm-up.
  Follow [Studio preview rules](../Reference/Visualizer_Studio.md) and `tests/test_studio_preview_pacing.py`.
  - [ ] Material edits. Satin at time zero replayed 92 steps despite identical compiled controls. Derive history identity
    from production simulation inputs. Prove zero extra steps, new scene and exact fresh-replay equivalence across
    checkpoint restores. Keep dynamic edits on exact replay.
  - [ ] Remaining Waveform commits can cost a preview gap of 0.6-0.86 s (five a run: `[STUDIO] preview gap ... replaying
    commit '<name>'`, and one busy GUI thread right after the open): attribute with `--gui-stall-stacks`, then cut at
    the owner.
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
