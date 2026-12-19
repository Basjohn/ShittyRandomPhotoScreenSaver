# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects covers Extruded Bubble's glass losing its fill near the surface, an L settings
fingerprint that omits a key three modes borrow, four watches with no work owed (an unreproduced Studio tooltip failure,
an unreproduced rehearsal probe failure, an unreproduced Extruded Bubble P repeat frame, an unreproduced 18 Dec stall
pair) and a lab check owed at reuse.

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] **Extruded Bubble's glass loses its fill partway up, the more the nearer the surface (operator, 19 Dec; native
      too, seen for a few days).** The operator's screenshot (`.artifacts/evidence/visualizer/eb_glass_fill_20261219/
      operator_screenshot.png`, teal Kelp): a large bubble's lower part holds its darker lensed fill while its upper part
      shows the water and surface ripples straight through, as if the fill stopped partway. Ruled out (19 Dec): the
      clear glass's off-frame fallback (`clearGlass` in `rendering/gl_programs/extruded_bubble_shade_glsl.py`: where the
      bent view leaves the frame it takes the unbent water behind the pixel); a diagnostic painting that fallback red
      found 0 pixels over six inputs of a 20 s 4K take of Preset 2 (Kelp Cathedral Soft Focus) values (the folder's
      `kelp_preset2_fixture.json`, `glass_diag.py`: the player in-process with the glass text patched, no build). Those
      frames' high bubbles show an even fill (the folder's crops), so the take has not reproduced it yet: Soft Focus
      defocuses the near layer, and the screenshot's bubbles are sharp (Preset 9, Kelp Cathedral, or the operator's own
      values may be what shows it). Next: a take with Preset 9's values and a bubble against the surface; then the
      suspects in order: the light shafts and surface drawn over the glass (`composite_overlay_shafts`), the clear
      glass's mirrored "opening" patch, and the non-clear trace's frame share (`shadeBubbleRay`'s `behind.a`). Capture
      recipe: `native_record_identity.py --mode extruded_bubble --recording anything_mixed2 --seconds 20 --delivery-only
      --presentation expanded --display-pixels 3840 2160 --dpr 1.0 --display-style default --settings-file <fixture>
      --preset-at 1.4 --deliveries <dir>/deliveries --out <dir>/identity`, frames by `glass_diag.py <root> <deliveries>
      <out> <start> <end> <0|1>`.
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
- [ ] **The L settings fingerprint omits a key three modes borrow (found 19 Dec, settings proposals 1 and 4 step 3).**
      Bubble, DevCurve and Neon Lake have no technical suffix of their own, so their technical cache reads Spectrum's
      `spectrum_lane_transient_mix` (`get_borrowed_setting_keys`, the activation carries it). `mode_reads_setting_key`,
      the one owner of which keys a mode reads for `settings_sha256` (`native_record_identity`), counts only the mode's
      slice, its lenders' and the shared keys, so a change of that Spectrum key moves those three modes' output without
      moving their settings fingerprint: an L compare would then report the difference as the code's. Next: admit
      `get_borrowed_setting_keys(mode)` in `mode_reads_setting_key`; that re-keys three modes' stored provenance, so it
      lands with a deliberate readmit of those stores at a re-baseline window (the lead's call), not on its own.
