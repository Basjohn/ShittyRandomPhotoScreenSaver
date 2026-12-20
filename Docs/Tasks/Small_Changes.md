# Small changes before the next primitive

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The operator's small changes of 18 Dec 2026, done after the Kelp Habitat merge, the reworked presets 2–7 and the debt
the merge left. Everything the operator listed has landed (git history and the owning guides hold it; the cut candidates
still worth trying moved to [Performance 8.V](Performance.md#8v-vulkan-path)). Left: the render thread's frame phases
stamped from C++ so the next stall names its kind, the Debian WSL2 check of Extruded Bubble with Kelp, the in-process
suite onto Vulkan with a review of the tests' waste and design (box 4), and the reactivity digests' two leftovers (4.5).
The boxes own the status.

## Index

- [Boxes](#boxes)

## Boxes

Left from the Kelp Habitat merge, done first:

- [ ] The Debian WSL2 check of Extruded Bubble with Kelp drawing hidden on Vulkan (probe the displays first). Import,
  the Linux-only tests, the saver and Settings passed at head on 20 Dec ([Linux_Plan](../../Linux_Plan.md)); the hold
  (operator, 19 Dec: until the defect and stall list is solved) is over. It runs with the Linux FSR parity build
  (Linux_Plan's upscaler box), one native build for both.
- [ ] **2.2 Stamp the render thread's frame phases from C++** (operator, 18 Dec: "seemed good except near the end I
  started getting a few stalls?"). The stalls' cause was found (Waveform display-wide on the 4K TV at about 80 % of the
  GPU, pushed into waits by other GPU work) and cut (the floor's VRS 2x1, the sky after the floor). What stays open: a
  GPU or driver block and a Python thread holding the GIL look the same in a frame trace, because the render-thread
  stamps (`scene_controller._trace_*`, direct connections to the window's frame signals) are Python slots that need the
  GIL. Stamp those phases in C++ beside the native frame driver (a fixed ring read on the GUI thread, on the clock
  `time.perf_counter_ns` reads), so the next stall's trace names its kind. Evidence of the 18 Dec stalls:
  `.artifacts/evidence/display/d1_run/20261218_stall_*`,
  `.artifacts/evidence/visualizers/waveform_ribbon/live_check/20261218_stall_game60`.
- [ ] **4. Run the in-process suite on Vulkan, the default**: [Hygiene's box](Hygiene.md). The recipe, locked 19 Dec:
  [Vulkan_Tool_Migration](../Guides/Vulkan_Tool_Migration.md). At the same time, examine the tests for waste, churn,
  excessive length and poor logic or design, and fix what is found or record it there. Replace brittleness with
  durability where it fits (operator, 18 Dec): a test proves a setting works and functions, never its exact value; exact
  values stay only in reactivity work and its hashes ([Test_Durability](../Guides/Test_Durability.md)).
  - [ ] **Tools still on OpenGL (survey, 18 Dec; read-only).** Must migrate to the Vulkan hidden host
        (`rendering/native/hosts.py::HiddenHost`, the core's readback as in `native/core/python/host_check.py` and
        `tools/visualizer_replay/native_stream_player.py`): the two GL hidden hosts everything else leans on,
        `tools/expanded_visualizer_evidence.py` (`HiddenDisplayHost`: moved 19 Dec, Phase 1, onto the native core's kept
        host; its tool pin flipped) and `tools/onboarding_preview_foundry.py` (its own `_HiddenQuickScene` GL host, pin,
        pops `QSG_RHI_BACKEND`); their dependents `now_playing_edit_sheet.py`, `expanded_display_styles_evidence.py`,
        `card_surface_capture.py`, `qtquick_achievement_pulse_smoke.py`, `neon_lake_capture.py` (check whether its
        snapshot builder needs the GL host), `native_schema_check.py` and
        `visualizer_replay/{coverage_windows, engine_main_cost, engine_read_audit, live_engine_cost, live_engine_gate}.py`;
        the replay tools pinning `backend="opengl"`:
        `visualizer_replay/{owner_production_replay, owner_worker_gate, spectrum_filter_diagnostic, native_record_identity}.py`;
        defaults to flip to Vulkan: `owner_render_parity.py --api`, `bubble_particle_brightness_probe.py --backend`;
        check `overhead_baseline.py`'s pin and `native_stream_cost.py`'s branch guard. Legitimately OpenGL (they measure
        the fallback): `conventions_identity`, `compute_pass_identity`, `gl_object_ledger`, `gpu_load_generator`,
        `bench_stability`, the `labs/*` GL probes and the unhosted `qtquick_*_smoke` widget smokes (move them to the
        hidden host only if Vulkan coverage is wanted). Order: the two hosts first (one shared Vulkan evidence host),
        then their dependents, then the pins.
- [ ] **4.5 Reactivity captures name what they digest** (operator, 18 Dec: "update the hashes by running only the new
  and missing content and adding that ... with the names ... for easier future reference"). Built 18 Dec in
  `tools/visualizer_replay/native_record_identity.py` (`NativeDigests`; `--store capture --convert [--proof]`; tests
  `tests/test_reactivity_named_digests.py`). A capture digests and keeps the names of:
  - the record's fields (its header aside);
  - settings and card keys, with sizes and each variant part by position;
  - each block's members.

  A compare digests over exactly the stored names, so a later feature moves nothing and only its own admitted sentinel
  judges it. Stored and verified by a plain compare on every column:
  - Extruded Bubble: all 13 L entries converted from the 8 Dec capture, each with its geometry identical at every
    input (the variant-b sentinel's stale provenance refreshed with it);
  - Neon Lake: 195 entries captured fresh;
  - Waveform: 5 entries captured fresh.

  The re-baseline of 19 Dec made every store named and drawn on Vulkan (Fast_Reactivity_Baselines 11.2; old files
  and the proof in `.artifacts/evidence/visualizers/<mode>/reactivity_rebaseline/20261219_*`). Left:
  - [ ] A run that sets a feature newer than its capture to anything but off is refused before replay (11.2). Today the
        newer names are only reported (`left_out`).
  - [ ] `--proof` binds the P report's module and runtime identity to the replay's.
