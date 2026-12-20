# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects covers an L settings fingerprint that omits the keys six modes borrow, four
hand-edit and dead-path findings from the audit of settings steps 2 and 3, four watches with no work owed (an
unreproduced Studio tooltip failure, an unreproduced rehearsal probe failure, an unreproduced Extruded Bubble P repeat
frame, an unreproduced 18 Dec stall pair) and a lab check owed at reuse.

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] **Watch, no work owed: a Studio tooltip test failed once under the chunked suite's load (19 Dec, the suite after
      proposal 3).** `tests/test_studio_tooltip.py::test_a_long_row_tip_wraps_inside_the_window_in_each_studios_theme`
      raised "the long row tooltip never showed" in a GPU-exclusive batch (`batch_22.log`, run
      `20261219_144323_d244583e`) and passes alone. Not reproduced twice beside a second chunked batch of six Studio
      files (19 Dec, both runs passed, 12-file and 2-file batches). If it recurs: log each re-hover's target (its scene
      rect, the item under the pointer) to find what takes the hover, before touching the guard.
- [ ] **Watch, no work owed: the rehearsal window's probe failed once (19 Dec, the first run on the ABI 79 module).**
      `tests/test_quick_backend_owner.py::test_the_rehearsal_window_renders_on_the_native_core_device_and_completes_its_start`
      failed at `_probe`'s assertion (the probe process exited nonzero or printed no `PROBE` line) in a combined run
      with `test_native_upscale_step.py`, `test_eb_whole_scene_upscale.py`, the Studio file and
      `test_native_expanded_delivery.py`, minutes after the module was copied in; its output was not kept. Not
      reproduced: the test alone ten times and its file three times (34 each) all passed. If it recurs: keep the whole
      assertion message (the probe's stdout and stderr) and note whether the module or its pipeline cache was new.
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
- [ ] **Audit of settings steps 2 and 3 (20 Dec): four findings with no production caller or only on hand-edited
      input.** The three must-fix findings are fixed (the borrowed analysis split, the view write's labels, frozen memo
      input); these remain. (1) `SettingsManager.set_spotify_visualizer_settings` (`core/settings/settings_manager.py`
      ~1760) would store a `for_activation` composite's partial modes and reset the unbuilt ones; no production caller:
      refuse a partial composite or delete the method. (2) The preset overlay and the active mode's Rainbow fix-up are
      written twice (`core/settings/models/visualizer/composite.py` ~209-214 and `visualizer_settings_snapshot.py`
      ~99-107): one owner. (3) An activation no longer refuses legacy keys in slices it does not request
      (`visualizer_settings_snapshot.py` ~164): confirm the load migration covers them, or refuse there. (4) Hand edits
      only: a stray Rainbow key on a mode with no Rainbow family reaches the shared mirror unadmitted (`_shared.py`
      ~219), and a junk-string active member can disagree with its mirror (`_mode_model.py` ~66-68, 241). Detail: the
      Auditor's report, `.artifacts/scratch/auditor/settings_step23/REPORT.md`.
- [ ] **The L settings fingerprint omits the keys six modes borrow (found 19 Dec, settings proposals 1 and 4 step 3;
      widened 20 Dec).** Bubble, DevCurve and Neon Lake have no technical suffix of their own, so their technical cache
      reads Spectrum's `spectrum_lane_transient_mix`; since the audit fix of 20 Dec, Bubble, Oscilloscope, DevCurve,
      Extruded Bubble and Waveform Ribbon also borrow Spectrum's analysis split (`spectrum_mirrored` and both notch
      lists) for their FFT zones (`get_borrowed_setting_keys`, the activation carries them). `mode_reads_setting_key`,
      the one owner of which keys a mode reads for `settings_sha256` (`native_record_identity`), counts only the mode's
      slice, its lenders' and the shared keys, so a change of those Spectrum keys moves those modes' output without
      moving their settings fingerprint: an L compare would then report the difference as the code's. Next: admit
      `get_borrowed_setting_keys(mode)` in `mode_reads_setting_key`; that re-keys six modes' stored provenance, so it
      lands with a deliberate readmit of those stores at a re-baseline window (the lead's call), not on its own.
