# HISTORICAL WORK: Waveform Ribbon performance (1 and 2 December 2026)

## Summary

The investigation looked for work in Waveform Ribbon that could go without changing a pixel, its reactivity or its
cadence. It found several exact savings on the CPU and in the floor's shader, and all of them landed. The record is kept
for the per-part GPU costs, for the suspected cause it disproved and for the ideas it ruled out.
`Docs/Tasks/Performance.md` section 8.W holds the latest figures and says when to reopen.

## Index

- [What was done](#what-was-done)
- [What was measured](#what-was-measured)
- [Disproved or decided against](#disproved-or-decided-against)
- [Where a follow-up would start](#where-a-follow-up-would-start)

## What was done

Full text: `git show 5aef6ee6d:Docs/Future_Work/Waveform_Performance_Investigation.md`. Every change kept all stored
references byte for byte.

| What | Saving | Commit |
| --- | --- | --- |
| Skip the floor's material reads where the specular pass does not use them (G01) | about 0.454 ms of hidden GPU time for the whole render | `50019eb15` |
| No recursion or temporary tuples for plain numbers in the record (B02) | within the encoding figures | `c35fa71c4` |
| Reuse identical spline and pulse expressions | within the encoding figures | `08a8d9f7d` |
| Reuse the floor's equal field samples, cheaper validation (G02c, B05) | 0.05185 ms of GPU time, about 1.5 % | `29958d292` |
| One batch for the ribbons' end points (B06) | encoding 2.8879 to 2.6212 ms, about 10 % | `1e669d5e0` |

The first slice, batching the bounds, had already cut the encoding from 3.575 to 2.9483 ms in a separate take. Figures
from different tools do not add up to one total, and none of them is a live frame rate.

## What was measured

Conditions: hidden host 3822x2142, item 3798x2118, Vulkan, RTX 4090, Qt 6.12.0, ABI 57, GPU clock not pinned. The cost
per part is from before the shader changes, the ablation from after G01.

| Part | Median ms |
| --- | --- |
| floor | 1.790 |
| floor pre-pass | 0.673 |
| ribbon resolve | 0.376 |
| sky | 0.299 |
| ribbon body | 0.219 |
| sky mirror | 0.104 |
| whole record | 3.813 |

| Floor with a feature switched off (a diagnosis, never a proposal) | Whole record ms |
| --- | --- |
| as delivered | 3.56 |
| rigid floor | 2.79 |
| no light on the floor | 3.43 |
| both | 2.67 |

So the floor's give costs about 0.78 ms and its light about 0.13 ms.

## Disproved or decided against

- **Recurring native allocation or rebinding.** 240 warm records made no new buffer, upload, target, build or rebind,
  and the stream writes took 0.051 of 0.493 ms. A transport rewrite or a cache has no ground here.
- **Fewer solver iterations, persistent caches, a lower resolution, or any change to cadence or pacing.** Not admitted.
- **Timing a small shader change on a busy GPU.** Two runs were useless; the same test on an idle GPU repeated within
  0.01 ms.

## Where a follow-up would start

The mode's production gap was not on the GPU. In the operator's session of 2 December it drew 67 to 70 frames a second.
Of the 13.0 to 13.5 ms from a new frame to its swap, 4.2 to 4.6 ms was the GUI thread building the record; the rest was
not attributed. Start there, and only for a measured regression.
