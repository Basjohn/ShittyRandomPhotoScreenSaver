# HISTORICAL WORK: native core and Vulkan audit (30 November 2026)

## Summary

The audit asked why Extruded Bubble at 4K seemed to cost the GPU twice as much on Vulkan as on OpenGL. It did not:
Windows' counters read OpenGL at about half of its real GPU time, and by the driver's own figures both APIs cost the
same. The record is kept for its measured frame costs, one optimisation that was built, measured and rejected, and the
reasons behind today's measuring rules. Those rules are owned by
`Docs/Guardrails/Performance_Optimization_Contract.md`, section 5.

## Index

- [What was found](#what-was-found)
- [What was measured](#what-was-measured)
  - [G2. The same work reads 80 % and 12 %](#g2-the-same-work-reads-80--and-12-)
  - [GPU timestamps under another process's load](#gpu-timestamps-under-another-processs-load)
- [Decided against](#decided-against)
- [What came of it](#what-came-of-it)
- [Where a follow-up would start](#where-a-follow-up-would-start)

## What was found

Full text, with every take and evidence folder:
`git show 5aef6ee6d:Docs/Future_Work/Native_Core_Vulkan_Audit.md`.

- The native core is neither a Vulkan fault nor twice as dear by design. At the same scene it cost about what the Python
  renderer did.
- The "Vulkan 69-90 % against OpenGL 30-50 %" seen in Task Manager was the counter, plus a low GPU clock.
- Before the Python renderer was deleted, Vulkan paid for two paths. The deletion halved Extruded Bubble's GPU time a
  frame (9.04 to 4.69 ms) and nearly doubled its frame rate (47.2 to 88.5).
- Waveform Ribbon and Shockwave Grid were short on the CPU side on both APIs, not on the GPU.

## What was measured

Conditions: RTX 4090, hidden on Display 1, the recorded take `anything_mixed2`, the operator's profile, 90 Hz paced.

| Extruded Bubble, own-process 3D engine time a frame | Vulkan | Native OpenGL | Python OpenGL |
| --- | --- | --- | --- |
| 4K | 4.5 ms | 4.2 ms | 5.5 ms (its own larger blur radii) |
| 2560x1408, same radii | 3.3-3.6 ms | 3.5 ms | 2.8 ms |

| Bubble at 4K, both at 2775 MHz | Vulkan | OpenGL |
| --- | --- | --- |
| nvidia-smi utilisation, median / p90 | 43 / 53 % | 43 / 52 % |
| Whole-window frame timer, median | 5.04 ms | 4.90 ms |
| Windows' PDH 3D engine counter | 43.8 % | 19.2 % |

- Bubble's wake trail was about 80 % of its frame on both APIs. The tile pass (`78c03d1ad`) followed from that.
- Video memory follows the mode: Extruded Bubble 2,260.6 MB, down to 1,036 MB after a switch away. No leak.

### G2. The same work reads 80 % and 12 %

With only the saver running, the driver holds the GPU clock low, so the same frame fills more of each interval: Extruded
Bubble read 74 to 82 % on a quiet machine, and Shockwave Grid with Extruded Bubble 12.2 % once the operator's other load
had raised the clock. Both drew 90 frames a second. The clock did not explain all of it: at full clock that window
should still have read about 35 to 40 %. That is why each usage sample records the clock and the system's 3D share.

### GPU timestamps under another process's load

On the same frames, timestamps read 9.15-9.57 ms on Vulkan against 4.5-4.6 ms of own-process engine time, and 12.59
against 4.2 ms on native OpenGL. The other process's slices are counted in.

## Decided against

- **3a. Skipping redundant multisample resolves of the scene target** (three of six a frame in Extruded Bubble). Built
  at ABI 54 (`7aa2846d1`) and proved exact, then measured in three alternating pairs per API at 4K: OpenGL 0.85 ms
  dearer in every pair, no gain on Vulkan. Reverted. The resolve count is not where that mode's time is.
- **Clearing scene targets at the pass's begin on Vulkan** instead of by a draw: exact, but worth nothing (1.292 against
  1.287 ms for the whole run). **Overturned on 26 Dec** for targets of one sample (ABI 96): .09 to .20 ms a whole frame
  at 4K, the card held by nothing else, in the modes that open four to eight of them.
- **A fixed extra cost of the Vulkan window:** withdrawn. By nvidia-smi it is under about 0.2 ms.
- **2x instead of 4x multisampling, and cheaper per-pixel work:** lossy, and not justified by these figures.

## What came of it

| What | Commits |
| --- | --- |
| A mode visited again costs the GUI thread 4.9 ms instead of 61 to 65 | `0a1577f0d` |
| Shockwave Grid's basin mesh no longer built value by value in Python (R-281) | `0d9651c28` |
| Waveform's first entry off the GUI thread | `982253a95`, `f1f65b7a0` |
| Bubble's tile pass | `78c03d1ad` |
| The GPU clock and the system's 3D share in every usage sample | `core/gpu_load/nvml.py` (then `core/performance/nvml_clock.py`), `usage_sampler.py` |

## Where a follow-up would start

- Not worth work (operator, 16 Dec): a hover Rotate outside Edit holds the GUI thread 160 to 180 ms, which an
  orientation flip hides, and the first visit to a mode after a Settings change costs about 55 ms once.
- Extruded Bubble's shells were its largest unit and did not grow with the size, so they are not fill-bound. Splitting
  them needs a per-draw GPU capture tool, which is not installed.
- A visible window was never compared with a hidden one under controlled conditions.
