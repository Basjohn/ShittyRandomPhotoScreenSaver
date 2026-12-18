# Small changes before the next primitive

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The operator's small changes of 18 Dec 2026, done after the Kelp Habitat merge, the reworked presets 2–7 and the debt
the merge left. Landed: Neon Lake's Vertex Trace and sky drift following the voice, the terrain's Smooth brush, the
Waveform ribbon idling at half speed with its Studio gradient blocks moving both ways, Select Preset in the context
menu, Ctrl+\ saving the whole screen in script runs, the Waveform ribbon's sides drawn without the lens's warp, and
camera saves that rebuild no context menu. Left: Waveform's 4K display-wide floor cost behind the operator's stalls (VRS
first), the in-process test suite moves onto Vulkan with a review of the tests' waste and design, then a full project
build from GitHub. The boxes own the status.

## Index

- [Boxes](#boxes)

## Boxes

Left from the Kelp Habitat merge, done first:

- [ ] The Debian WSL2 check at ABI 65 (the lead's call; probe the displays first): import, hidden Vulkan drawing, and
  Extruded Bubble with Kelp on Linux.

The operator's items:

- [ ] **2.2 Stalls near the end of a Waveform run** (operator, 18 Dec: "seemed good except near the end I started
  getting a few stalls?"; "Overlap doesn't excuse it"). Their run (12:55-12:57, frame trace on) froze 1.8 s, 1.3 s and
  0.37 s, and 50-90 ms a few times. **Fixed:** the orbit save and the camera reset rebuilt the context menus (1.6-2.5 ms
  of a 5.4-5.7 ms gesture under game60), which read no camera value and rebuild when opened
  ([contract](../Architecture/Settings_Bucket_Persistence_Contract.md#scoped-camera-saves-and-notice-readers)).
  **Measured, not app work:** in every hitch over 40 ms the render thread sat in frame begin or in submit and present,
  and the GUI waited at Qt's sync behind it; the logical clock ran on (161 ticks went by in the 1.8 s). Ruled out: the
  orbit save (5 ms, before the stall), the media lane (longest task 49.7 ms), GC (35 ms), the usage sampler. Not
  reproduced alone, under game60 (nothing over 43 ms after startup) or beside each Vulkan test group alone (36 ms).
  **Open:** a GPU or driver block and a Python thread holding the GIL look the same in the trace, because the
  render-thread stamps are Python slots that need the GIL. Stamp those phases from C++ (the native frame driver already
  sits on `beforeRendering`), so the next stall names its kind. **Cause found (18 Dec, D1 TV and per-pass timing):** the
  operator ran Waveform display-wide on the 4K TV, which my card-sized runs never measured. Display-wide alone it runs
  clean (worst 168 ms at startup, 92 ms at the expand click), but at about 80 % of the GPU, so any other GPU work (the
  test batch then, a game) pushes it into waits. Per-frame GPU at 4K display-wide (`--gpu-units`, hidden, about 80 fps):
  frozen set 4.10 ms, Silk Bands 4.33 ms, Silk Bands at the operator's pose 4.32 ms, Silk Bands with Floor Give 0 4.03
  ms; 7-8 Dec it was 3.2-3.5 ms (`Performance.md`). The floor is the biggest unit (Silk Bands: `floor` 2.0 ms, 0.85 ms
  without Give; `floor_prepass`, the 1920x1080 reflection term, 0.66-0.90 ms). **Next: cut the floor's 4K cost** VRS
  will be a 3D Quality toggle, on by default at every tier (operator, 18 Dec), through the existing rules. First the
  per-draw VRS A/B on the `floor` pass alone (operator, 18 Dec: "Would VRS help for this?"; rules and verdicts: [Vulkan
  performance research 6.2-6.4](../Future_Work/Native_Core_Vulkan_Performance_Research.md#62-vrs-architecture-rule): the
  floor is conditional, the mist a prime candidate, ribbons and strands never; 1x1 against 2x2, VRS the only variable;
  no acceptance gate, since the toggle turns it off (operator, 18 Dec)); then, if needed, (Floor Give and the floor at a
  reduced resolution where the picture allows, the prepass cap at display-wide), proved on the frozen set with
  `--gpu-units` and a 3x sheet, then re-run the test batch beside a display-wide D1 run. **After VRS lands (operator, 18
  Dec):** "You won't need my approval for acceptance since it's a toggle, if I dislike it we can rework it and I can
  just turn it off in 3D Quality no? After it has landed I would measure with and without it and then look for other cut
  areas and consider FSR & DLSS but only if you cannot find pixel identical cuts after VRS is in." The operator measures
  with and without; the next cuts sought are pixel-identical ones; DLSS and FSR (Scene3D_Quality_Architecture Q5) only
  if none remain. **VRS change set (mapped 18 Dec):** `rendering/native/mode.py` `ModePass` gains `shading_rate`
  (emitted only when set, as `viewport`); `native_route.py` sets 2x2 on `floor` only;
  `native/core/src/mode_content.h/.cpp` parse it (key whitelist, near the `viewport` parse, echoed), the pass pipeline
  helper sets `UsesShadingRate`, every draw sets its rate (1x1 for every other pass) gated on
  `QRhi::VariableRateShading` and `supportedShadingRates(samples)` (the scene target is 2x MSAA); the A/B is a renderer
  experiment with no Settings change; once it measures a saving, the toggle enters 3D Quality as the first feature of
  the quality-feature registry ([Scene3D_Quality_Architecture
  3.2](../Future_Work/Scene3D_Quality_Architecture.md#32-new-quality-feature-registry), not built yet; on by default at
  every tier), never a one-off key; the A/B admits it with `--vrs` (`core/diagnostics/experiment_flags.py`,
  `--app-arg=--vrs` in the live check); the flag exists for the A/B alone: it is deleted when the toggle lands and the
  3D Quality toggle (on by default) replaces it, never a standing A/B toggle (decision style, 30 Aug); ABI 65 -> 66
  (`abi.h`, `loader.py`); native build on GitHub only; proof packet per research 6.4. Evidence:
  `visualizers/waveform_ribbon/live_check/20261218_gpu_units_wide*`, `display/d1_run/20261218_tv_*`. Evidence:
  `.artifacts/evidence/display/d1_run/20261218_stall_*`,
  `.artifacts/evidence/visualizers/waveform_ribbon/live_check/20261218_stall_game60`.
- [ ] **4. Run the in-process suite on Vulkan, the default**: [Hygiene's box](Hygiene.md). At the same time, examine the
  tests for waste, churn, excessive length and poor logic or design, and fix what is found or record it there. Replace
  brittleness with durability where it fits (operator, 18 Dec): a test proves a setting works and functions, never its
  exact value; exact values stay only in reactivity work and its hashes
  ([Test_Durability](../Guides/Test_Durability.md)).
- [ ] **5. A full project build from GitHub** once box 4 has landed (operator, 18 Dec): both products, Windows
  and Linux, through `tools/github_remote_build.py` from the pushed commit, run in the background and its artifacts
  checked.
