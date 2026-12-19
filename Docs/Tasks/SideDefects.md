# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects covers an unbounded hidden-host frame wait, a Studio tooltip test that fails
under the suite's load, a Vulkan parity compare whose hashes follow warm-up timing, an L settings fingerprint that omits
a borrowed key, two reds on main's code after the whole-scene upscale, two watches with no work owed (an unreproduced
Extruded Bubble P repeat frame, an unreproduced 18 Dec stall pair) and a lab check owed at reuse.

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] **The core's `frames(n)` has no deadline of its own (found 19 Dec, R-309's diagnosis).** `host_frames`
      (`native/core/src/module.cpp:489`) waits for the hidden host's render thread with no bound, so a stuck render
      thread would hang a tool or test forever instead of raising with a reason (R-309 was a Python loop, not this). Not
      a plain timeout: `RenderThread::run` is a blocking queued call whose work captures the caller's stack
      (`renderFrames`' `&ok`, `&lostError`, the host's `&s`), so a wait that timed out and returned would let the render
      thread write into a dead frame. The safe shape: the work's results held on the heap, a timeout marking the host
      wedged (every later call refuses with the step it was in, and close leaks the thread instead of joining it), the
      deadline generous (first-frame pipeline compiles). Lifecycle code, so the lead's review; no live hang needs it
      (R-309 was Python), so it waits for the next native work on the hidden host.
- [ ] **A Studio tooltip test fails under the chunked suite's load (found 19 Dec, the suite after proposal 3).**
      `tests/test_studio_tooltip.py::test_a_long_row_tip_wraps_inside_the_window_in_each_studios_theme` raised "the
      long row tooltip never showed" in a GPU-exclusive batch (`batch_22.log`, run `20261219_144323_d244583e`) after
      its 45 s guard and its two-second re-hover, and passes alone (8 s). Next: rerun that batch's files beside a second
      batch; if it fails again, log each re-hover's target (its scene rect, the item under the pointer) to find what
      takes the hover, before touching the guard.
- [ ] **The Vulkan parity compare's hashes follow pipeline warm-up timing (found 19 Dec, the Codex migration's batch
      3).** `owner_render_parity --native --native-only` (Vulkan by default since that batch) reads a playing record
      that spent its draw building pipelines as the target the core held (`warmAsksNextRecord`), as the product shows
      it; how many inputs warm depends on the pipeline cache and load, so a traced and an uninstrumented run of Spectrum
      to Extruded Bubble differed at 12 hashes (16 and 4 warming inputs). A compare against a stored baseline can then
      fail falsely. The likely fix: the compare warms every unit before its first timed input (the cost tool's
      `diagnostic_warm_all` policy), its warm-up held out of the hashes; proof: two runs of that replay with the cache
      cleared between them agree on every hash. Evidence `architecture/vulkan_tool_migration/20261219_codex`.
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
- [ ] **Two reds on main's code after the whole-scene upscale (found 19 Dec, settings step 3's run of its files;
      neither file differs from main).** `tests/test_native_core_release_timing.py::
      test_every_qrhi_resource_of_the_core_is_retired_by_delete_later` finds raw `QRhiTexture` in
      `native/core/src/scene_upscale.cpp` (three) and `scene_upscale.h` (one), the rule being that every QRhi resource
      of the core is a `RhiOwned` retired by `deleteLater`; and `tests/test_tool_preset_identity.py::
      test_projection_gate_probe_names_no_preset_in_code` fails in `extruded_bubble_projection_gate_probe.check_owners`,
      which still asserts `near_coc, near_max = 22.0 * optical / 941.0` in `rendering/native/extruded_bubble_values.py`,
      where e7e8ada2b made it `card_optical` (the near CoC follows the card after DLSS). Next, for the upscale's owner:
      the textures held as `RhiOwned` (lifecycle code, the lead's review), and the probe's assertion following the card
      optical if that is the intended owner.
