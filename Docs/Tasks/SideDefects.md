# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a hidden-host hang on Vulkan, a Studio tooltip test that fails under the
suite's load, two watches with no work owed (an unreproduced Extruded Bubble P repeat frame, an unreproduced 18 Dec
stall pair) and a lab check owed at reuse.

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] **The display-styles evidence tool hangs the hidden host on Vulkan (found 19 Dec, the suite after proposal 3).**
      `tests/test_spectrum_offline_geometry.py::test_expanded_style_diagnostic_replaces_canonical_fact_before_input`
      blocks forever, alone as in the suite (batch 08 killed at 900 s): `settle_style` -> `HiddenDisplayHost.render` ->
      the core's `frames(1)` never returns, so the settle loop's own deadline never fires. The tool moved to Vulkan
      today (779e38c77). With the Workhorse: native stacks, the fix at its owner, and `frames()` raising with a reason
      rather than blocking a caller forever.
- [ ] **A Studio tooltip test fails under the chunked suite's load (found 19 Dec, the suite after proposal 3).**
      `tests/test_studio_tooltip.py::test_a_long_row_tip_wraps_inside_the_window_in_each_studios_theme` raised "the
      long row tooltip never showed" in a GPU-exclusive batch (`batch_22.log`, run `20261219_144323_d244583e`) after
      its 45 s guard and its two-second re-hover, and passes alone (8 s). Next: rerun that batch's files beside a second
      batch; if it fails again, log each re-hover's target (its scene rect, the item under the pointer) to find what
      takes the hover, before touching the guard.
- [ ] **Watch, no work owed: one transient Vulkan frame in Extruded Bubble's P repeat (19 Dec, the re-baseline).** The
      capture's repeat (a fresh player process) drew input 149 differently once (`f91c9865…` against the first pass's
      `9fbadbcb…`; `20261219_capture_extruded_bubble`), so that capture was refused. Not reproduced: the same capture on
      the same module passed all 5455 frames, and six sequential and eight four-wide concurrent fresh players over
      inputs 0-199 agreed on every frame; the `kelp_layout` entries sample no item texture and dispatch once, so neither
      R-302 nor trigger tracking fits. If it recurs: keep that run's deliveries and `failing_frames`, rerun only the
      repeat on them before changing anything.
- [ ] **Watch, no work owed: two GUI stalls the trace could not attribute (the operator's run, 18 Dec 17:28:22-24,
      D1).** 260 and 298 ms inside `app.exec()`, while a GitHub build was downloading and import-checking native
      modules. Not reproduced twice with that trigger (19 Dec, visible D1 with a native build re-download and import
      check mid-run: quiet, `20261219_visible_d1_recover`, and under `--game60` with Extruded Bubble display-wide,
      `20261219_visible_d1_eb_game60`: no frame gap over 43 ms). If it recurs, that run's frame trace and stall stacks
      name it; the Extruded Bubble load box in Performance owns the 45-64 ms stalls.
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.