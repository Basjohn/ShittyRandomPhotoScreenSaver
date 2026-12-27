# HISTORICAL WORK: upscaler placement and build (19 to 27 December 2026)

Live owner: [DLSS and FSR in the native core](../Guides/Upscalers_DLSS_FSR.md). Nothing here is an instruction.

## Summary

Where the upscalers could pay was measured first, then the whole of Extruded Bubble's opaque scene took DLSS and FSR.
The defocus layer's highlight sprites, the cheaper lever, were cut exactly before that.

## Index

- [Placement by numbers](#placement-by-numbers)
- [What was built](#what-was-built)
- [Rejected, and why](#rejected-and-why)
- [Where to go on](#where-to-go-on)

## Placement by numbers

4K, RTX 4090, `native_stream_cost.py --scale 4k`. An upscaler was never to take glass, particles or flashes: they have
no single motion and ghost.

- Waveform's whole frame was below one DLSS evaluate (.93 ms; preset 4: .88 against .59 at Quality's input). Neon Lake
  1.30 against .78 ms, Bubble .40 against .19, Sphere .16 against .09, Extruded Spectrum .09 against .05.
- Extruded Bubble without Kelp Habitat: the opaque run .74 to 2.73 ms; DLSS Quality nets +.59 ms at best and loses .52
  on a sparse take. With it: the opaque run 2.64 ms, the glass run .70 median and 4.53 (14.4 p90) with bubbles close.
- The whole scene at Quality's input size against native, bubbles close: 9.2 ms median and 22.7 p90 against 4.5 and 8.8
  (`20261219_eb_kelp`, `whole_scene_*`). So the whole scene was taken.
- `native_stream_cost.py` times its units over the first 240 frames and the whole record over the next 240: compare over
  one window.

## What was built

- **Defocus sprite cull** (`native/core/shaders/defocus_cull.comp`): one indirect command per 256-texel segment keeps
  today's vertex shader, instances and order. `near_defocus` 5.32 to 1.16 ms at 4K, 3,495 frames hash-identical, the
  negative control differing in 497.
- **The whole-scene upscale** (commits of 19 Dec; ABI 69 to 79): the scaled scene with a bilinear lift, then DLSS in the
  frame, particles and glass drawn on the card after it, initialisation off the frame, the Render Method row, then FSR.
  P3 and P4 and P2.3 were accepted by the operator (19 Dec).
- Against native over the orbit take (PSNR): DLSS 38.16 dB with the card-size glass (35.24 with it through DLSS); FSR
  39.73 against DLSS 38.05 whole, 31.84 against 30.79 on the strongest edges. Cost at the card's size: FSR 5.14 ms
  whole, DLSS 5.38, native 6.81.
- Evidence: `.artifacts/evidence/performance/{upscalers,defocus}/202612*`.

## Rejected, and why

- **A per-layer upscale** (backdrop, ribbons): saves less than the step costs.
- **An exact early-out in the defocus gather** (an average mask): 77 pixels differed (fp16 flush).
- **An appended list of bright texels** for the sprites: additive blending into half floats is order-sensitive, so
  pixels would be nondeterministic.
- **DLSS's current-colour bias mask** (glass through DLSS): bit-identical to no mask; only preset F reads it. The glass,
  specks and near layer draw at the card's size instead (through DLSS they lost their grain and ghosted).
- **DLSS Balanced for Extruded Bubble**: 39.45 dB against Quality's 38.02 and the same cost (5.37 against 5.35 ms),
  because everything after the step is the card's size.
- **A raw frame-time comparison on takes of different loads**: take frame times were not comparable between sittings.

## Where to go on

The open box for Neon Lake and Rain Slick stands in the live page's break-even section.
