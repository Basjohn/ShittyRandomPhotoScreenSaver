# Native Bubble diagnostics

Bubble's own tools for each proof layer and its Display 1 timing control. The owner replay, fade-input and component
probes (`bubble_native_diagnostics`) judged the native item against the Python renderer; they went with it (one
renderer, `Current_Plan.md`). Findings and retained receipts of the port are in
[Native Bubble Parity Investigation](../Future_Work/Native_Bubble_Parity_Investigation.md). The class-word upload failure
is recorded in [R-238](../Historical_Bugs/R-238_OpenGL_Unsigned_Uniform_Arrays_Dropped_Class_Words.md);
[Native Parity And Timing Proof](Native_Parity_And_Timing_Proof.md) owns the separate recorded-music optimization
gate; the stored references are in [Fast Reactivity Baselines](Fast_Reactivity_Baselines.md).

## Display 1 timing control

Use `tools/visualizer_live_check.py --mode bubble --display 1` with recorded audio, the same copied display settings and
fresh evidence labels. Alternate `--app-arg=--graphics-backend=vulkan` and `--app-arg=--graphics-backend=opengl` in paired
runs. Add `--no-perf-hud-text` to the suppression arm. It consumes the held text in the child harness while keeping PERF
sampling and frame tracing active. Verify that `GUI_PERF_HUD_UPDATE` records are present in the control and absent in the
suppression arm. Compare Qt frame-begin gaps and correlated Visualizer swap gaps with the sampled GPU clocks.

## Optimisation gate

The rules for what to run, how much, and when it passes belong to `Native_Parity_And_Timing_Proof.md` (layers L, P, T,
C and its change-type table). This section names only Bubble's own tools for each layer:

- **L:** `tools/visualizer_replay/bubble_parity.py` save/compare, and the real-music byte-parity lock
  (the `bubble_fidelity.py` observer), for any change that touches the simulation, settings or packing; the stored
  digests through `native_record_identity.py --mode bubble --store compare`.
- **P:** the stored baselines' layer P (`native_record_identity.py --store compare --layers P`, played by
  `native_stream_player.py`), or `owner_render_parity.py --native --mode bubble --against <accepted run>`.
- **T:** `bubble_judder.py` and `bubble_breathing_continuity.py` on recorded music, beside the guide's general T tools.
- **C:** `bubble_cost_matrix.py` (per pass and per stage, through `bubble_check.py`'s `_native_cost`),
  `native_stream_cost.py`, `tools/overhead_baseline.py`.

For an optimization investigation, capture a matched before/after pair. These are not GPU benchmarks and do not replace
the guide's recorded-music layers, exact logical fidelity, independent performance/reactivity measurement and live operator
acceptance.
