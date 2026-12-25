# Native Bubble diagnostics

Bubble's own tools for each proof layer and its Display 1 timing control. The owner replay, fade-input and component
probes (`bubble_native_diagnostics`) judged the native item against the Python renderer; they went with it (one
renderer, `Current_Plan.md`). Findings and retained receipts of the port are in [Native Bubble Parity
Investigation](../Future_Work/Native_Bubble_Parity_Investigation.md). The class-word upload failure is recorded in
[R-238](../Historical_Bugs/R-238_OpenGL_Unsigned_Uniform_Arrays_Dropped_Class_Words.md); [Native Parity And Timing
Proof](Native_Parity_And_Timing_Proof.md) owns the separate recorded-music optimization gate; the stored references are
in [Fast Reactivity Baselines](Fast_Reactivity_Baselines.md).

## Display 1 timing control

Use `tools/visualizer_live_check.py --mode bubble --display 1` with recorded audio, the same copied display settings and
fresh evidence labels. Alternate `--app-arg=--graphics-backend=vulkan` and `--app-arg=--graphics-backend=opengl` in
paired runs. Add `--no-perf-hud-text` to the suppression arm. It consumes the held text in the child harness while
keeping PERF sampling and frame tracing active. Verify that `GUI_PERF_HUD_UPDATE` records are present in the control and
absent in the suppression arm. Compare Qt frame-begin gaps and correlated Visualizer swap gaps with the sampled GPU
clocks.

## Optimisation gate

The rules for what to run, how much, and when it passes belong to `Native_Parity_And_Timing_Proof.md` (layers L, P, T,
C and its change-type table). This section names only Bubble's own tools for each layer:

- **L:** `tools/visualizer_replay/bubble_parity.py` save/compare, and the real-music byte-parity lock
  (the `bubble_fidelity.py` observer), for any change that touches the simulation, settings or packing; the stored
  digests through `native_record_identity.py --mode bubble --store compare`.
- **P (its code goes, nothing is stored since 26 Dec):** the stored baselines' layer P
  (`native_record_identity.py --store compare --layers P`, played by `native_stream_player.py`), or
  `owner_render_parity.py --native --mode bubble --against <accepted run>`.
- **T:** `bubble_judder.py` and `bubble_breathing_continuity.py` on recorded music, beside the guide's general T tools.
- **C:** `bubble_cost_matrix.py` (per pass and per stage, through `bubble_check.py`'s `_native_cost`),
  `native_stream_cost.py`.

For an optimization investigation, capture a matched before/after pair. These are not GPU benchmarks and do not replace
the guide's recorded-music layers, exact logical fidelity, independent performance/reactivity measurement and live
operator acceptance.

## Ambient particle brightness

`tools/bubble_particle_brightness_probe.py` isolates the ambient points on the native route and reads both the
RGBA16F `ambient.light` attachment and the final opaque-water pixels. The direct record sweep at 0, 1, 3 and 6
separates radiance amplitude from halo footprint: the accepted fragment response reaches its ceiling at 3, while
the existing vertex footprint still grows up to 6. Increasing integrated light alone therefore does not establish
more core brightness. The production emitter's held-envelope sweep is measured separately.

Glow Brightness is a presentation-only radiance multiplier, independent of Glow Intensity, Glow Reactivity and
Glow Spread. Its 1x setting selects the original packs, settings keys and uniform layout; higher settings up to
4x select an explicit ambient-points program variant whose extra material input multiplies emitted light after
the original response and opacity. Both variants include the same stage bodies, and the stock baked packs remain
byte-identical. The authored glow switch and gain select the variant: quiet and zero-emission samples keep an
enabled boosted program; interior gain edits only update its settings. Disabled glow uses the original program
even with a retained higher gain. Only crossing this boundary replaces the program through the existing feature
variant owner. No point record, envelope dynamics, size or vertex footprint changes. The water's existing hue-preserving
headroom compression still bounds final brightness; a particle colour with a full-intensity channel cannot gain
unlimited visible core light while retaining that hue.

Evidence `.artifacts/evidence/visualizers/bubble/brightness/20261212_review/` holds before/after native hash
comparisons and unscaled crops for the bright Champagne Piss and reactive Deep Sea Abyss presets. Preset files
are read only; the probe enables ambient glow in its private input when a bright preset has it disabled. The
square capture host contains the Studio's baseline 1.5-aspect card (512 by 341 content for a 512-square host),
so its lower black backing is expected. Radiance and visible core/halo metrics use the actual content dimensions.
Paired held-loud rest/subpixel-walk/rest captures bound stability without changing the production audio envelope.
`--roundtrip` captures unity, boost, interior gain, quiet, loud, disabled glow with retained gain, and unity on the
same native item; it asserts program call counts and exact returned unity pixels and writes replayable deliveries.
The delivery stream records the actual boosted-to-original `null` edge; an all-original stream keeps its prior
encoding. Canonical Layer L remains an exact comparison with the published references, without gain filtering.

The final Windows NVIDIA source proof retained 80/80 original default frame hashes across OpenGL and Vulkan;
the canonical `human_heavy1` Layer L input digests and 5,455 Vulkan Layer P frames remained exact. In the held
loud one-texel walk, raw integrated light varied by 0.139% at both 1x and 4x; the coverage attachments were identical
and each six-frame rest block was hash-identical. Final above-water integrated-light variation at 4x was 0.071%
on dark water and 0.100% on bright water (1x: 0.134% and 0.181%). These bound this controlled probe, separately
from production audio dynamics. `20261212_review/final_*` contains the paired crops and measured reports.
