# HISTORICAL WORK: native Bubble parity (Nov 2026)

## Summary

How close the native Bubble came to the Python one, what made the differences and what was accepted. The Python Bubble
is gone, so these comparisons cannot be run again. Bubble's own open boxes are in `Docs/Tasks/NativeModes.md`; the pixel
rule is D12 of [the decisions](../Future_Work/Native_Core_P3_Decisions.md); diagnostics: [Native Bubble
diagnostics](../Guides/Visualizer_Proofs.md#13-special-tools).

## Index

- [What was found and accepted](#what-was-found-and-accepted)
- [HUD timing control, 23 Nov (the timing receipt)](#hud-timing-control-23-nov-the-timing-receipt)

## What was found and accepted

- **The upload fault (fixed).** Qt 6.12.0's OpenGL QRhi uploads only the first word of an unsigned uniform array
  (`qrhigles2.cpp`). The words travel as one `uvec4`, and unsigned or bool uniform arrays are refused. A GPU debug draw
  that writes every scalar to an R32F target found it.
- **The mask's antialias fringe (accepted 17 Nov).** A quad at the exact radius lost pixel centres on its edge when
  reflected between the backends' row orders. The shared mask quad covers the antialias support, which changed Bubble's
  own picture only in that fringe (every changed pixel within 1.32 px of a hero's circle).
- **Steady differences** were one-level scatter (2,430 pixels over 322 inputs), D12's Bubble scatter.
- **Bounds accepted:** the two pixels at input 22 of `nightsolong_acousticsoft1` (21 Nov, unchanged on 23 Nov), D12's
  bound unchanged. One masked tie on input 337, at a mode switch, stayed open and can never be replayed now.
- **Ruled out** for the residual: a separate simulation or data owner, the mask's erase blend (wired), target sizes and
  row pairing, inherited opacity (1 in the fixture), an extra RGBA8 intermediate (bounded at two levels), float error in
  the UV (about 1.5e-5 texels).
- **Full receipts:** `git show 65476be36:Docs/Future_Work/Native_Bubble_Parity_Investigation.md`;
  `.artifacts/evidence/native_core/n5_1_bubble/`.

## HUD timing control, 23 Nov (the timing receipt)

Twelve 45-second live checks on Display 1 on one take and copied settings; counts are Qt frame-begin gaps over 16.7 ms
in the steady window. It does not show the HUD text writes to own the residual; the pairs disagreed and one ran under a
different GPU load.

| Backend | HUD text enabled | HUD text suppressed | GPU utilisation medians, enabled / suppressed |
| --- | ---: | ---: | ---: |
| Vulkan pair 1 | 15 | 27 | 39% / 39% |
| Vulkan pair 2 | 48 | 18 | 70% / 38% |
| Vulkan pair 3 | 15 | 10 | 36% / 36% |
| OpenGL pair 1 | 7 | 7 | 39% / 38% |
| OpenGL pair 2 | 11 | 11 | 67% / 70.5% |
| OpenGL pair 3 | 9 | 5 | 38% / 38% |

Evidence: `.artifacts/evidence/visualizers/bubble/live_check/20261123_layer_t_hud_ab/analysis.json`.
