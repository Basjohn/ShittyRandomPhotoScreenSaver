# Wallpaper image quality

Display → Image Quality offers one resampling choice. **Smooth** is the default fast Qt scaler;
**Hamming** is a lighter Pillow filter useful for downscaling detail; **Lanczos** retains fine detail with
a wider, more expensive filter. Sharpening is independent and only applies while downscaling.
HQ2x is a pixel-art enlargement algorithm, not a general photograph resampler, and is not offered here.

`display.resample_filter` is the sole current choice (`smooth`, `hamming`, `lanczos`). Existing profiles and SST
imports translate `display.use_lanczos=true` to `lanczos` and `false` to `smooth`, then remove the old key.
An explicit current choice wins. Defaults, UI, export, cache identity and worker payloads use only the new key.
The one-way bridge is `core/settings/resample_filter_input_compat.py`.

## Processing and ownership

- Smooth without sharpening uses the same QImage path in foreground and speculative workers. Cache hits must not
  change the image's appearance. Hamming, Lanczos and sharpened requests use shared Pillow mechanics in
  `rendering/image_quality.py`; the QImage quality adapter also calls those mechanics.
- Opaque wallpaper sources resize as RGB, avoiding RGBA premultiply/unpremultiply passes. Authored transparency
  composites over black once before resampling; only the display-sized result becomes opaque RGBA for transport.
- FILL computes the original virtual scale and integer centre crop, but samples only the visible destination.
  A small halo preserves sharpening support. A tall portrait no longer allocates a full offscreen enlarged canvas.
- Large reductions use Pillow's integer reduction stage followed by the chosen filter (`reducing_gap=3.0`). This
  is a quality-preserving approximation, not a promise of bit identity to a full direct Lanczos convolution.
  Tests bound detail differences and ROI rounding, including sharpening and extreme aspects.
- The existing lower-priority speculative worker decodes once per source batch for all requested display sizes.
  All filters and sharpening participate. A batch has one resolved quality choice; mixed-quality batches reject
  before decode. Cache keys and response manifests include filter and sharpen identity.
- Separate source batches are serialized and spaced by the canonical 100 ms `PREFETCH_STAGGER_MS` through one
  bounded continuation in the existing ThreadManager. New registrations cannot jump ahead of that gap; stale
  generations cannot submit another source and scheduling failure cannot strand lookahead. No per-frame checks,
  new threads or recurring polling timers are introduced; R-65/R-82 retirement and memory budgets remain binding.
- Existing count/byte bounds, foreground queue isolation, generation cancellation, native-copy ownership and
  shutdown retirement remain authoritative in `Docs/Contracts.md`. No new cache, worker role, timer or fallback
  is introduced. A failed selected filter is an error, never an implicit switch to Smooth.

## Decoding

`rendering/image_decode.py` owns three rules both workers and both quality paths share.

- **The cap (operator, 13 Dec).** A source whose decode would take more than 512 MB (width x height x 4 bytes) is
  refused unless the reduction below fits it. `configure_qt_decode_cap()` sets Qt's allocation limit to the same value:
  `main.py` calls it at start, and `decode_qimage` calls it before every Qt decode, so an image worker loads Qt's GUI
  library only when it first decodes with Qt (an idle worker stays Qt-GUI-free,
  `tests/test_visualizer_engine_frozen_spawn.py`). The workers had kept Qt's 256 MB default while the main process
  allowed 1 GB, so the soak's 9919x6985 photo (264 MB) failed in the worker. The cap is a ceiling per decode, not a
  reservation, and the main process decodes no wallpapers (feed images are right-sized with Pillow on download), so its
  lower ceiling changes nothing there. History (traced 14 Dec): the 1 GB came in 8 Nov 2025 (`b1a0bbc91`), when the main
  process decoded wallpapers, to fix "Large image fallbacks (Qt limit too low)": it let large photos through, it guarded
  no memory. The workers' 256 MB was never chosen: no commit set a limit there, and they inherited Qt's default when
  decoding moved to them, which brought that same failure back. No bug record credits either ceiling with preventing
  anything. The operator's second soak (14 Dec) held about 370 MB more main-process private memory while paused than the
  first; that was the Visualizer's drawn frame, not the cap (`Soak_Followups.md`, section 7).
- **Only an oversized JPEG decodes reduced.** A source that fits the cap decodes whole, as before. Reducing every
  large JPEG that still covers its display was measured and rejected (13 Dec, the six library JPEGs a 4K fill could
  halve): the default Smooth path kept 0.50-1.03 of the whole decode's sharpness (Laplacian variance), Lanczos
  0.81-0.92; even Pillow's own 2x headroom rule left Smooth at 0.81-0.93. An over-cap JPEG decodes at the smallest
  libjpeg scale (1/2, 1/4, 1/8) that fits the cap and still covers every selected display (fill covers, fit and
  shrink contain); if none does, it is refused. Both workers receive the same `cover_targets` and derive the same
  scale, so batch and foreground bytes stay identical and a batch still decodes once. Other formats cannot reduce
  and are refused over the cap. Sharpening decides from the true source size. Measured on the real worker at a 4K
  fill: the 15000x10800 photo (618 MB whole) now shows at 1/2 in 656 ms with a 265 MB peak, 48.8 dB (Smooth) and
  52.1 dB (Lanczos) from an uncapped whole decode; the 9919x6985 photo decodes whole in 461 ms with a 394 MB
  peak. The worker returned to 44 MB after each (37 MB before its first decode).
- **EXIF orientation** applies in both paths (Qt through the reader's auto-transform, Pillow through the same eight
  transposes), and the reduction uses the upright size. Pillow refuses sources above its own bomb guard (about
  179 MP).
- **Undecodable sources.** A refused or corrupt source comes back as a rejection marked `undecodable`; the engine
  logs it once at WARNING and removes it from the image queue for the session, so neither prefetch nor rotation
  retries it (the soak's worker decoded the refused photo seven times in twelve minutes). A missing or locked
  file is not marked: a drive may come back.

## Bounded processing measurements

Measured on the development machine with installed Pillow, three samples per case, median wall time, source
decode + scale + final RGBA bytes. Baseline is `e5602f02`'s foreground implementation; these measurements exclude
prefetch/cache benefit, process startup, IPC and GUI publication. Concurrent operator work and small sample counts
make them indicative, not latency guarantees.

| Source / FILL target | Previous Lanczos | Optimized Lanczos | Hamming |
| --- | ---: | ---: | ---: |
| Reported 4014×2258 PNG → 3840×2160 | 291 ms | 255 ms | 194 ms |
| Same PNG → 2560×1440 | 282 ms | 194 ms | 153 ms |
| Same PNG → 512×288 | 224 ms | 151 ms | 139 ms |
| Synthetic 1200×4000 portrait JPEG → 1920×1080 | 239 ms | 68 ms | — |

The portrait previously resized 1920×6400 pixels before discarding most of them. The optimized path resizes the visible
1920×1080 region. RGB resampling and bounded FILL work address processing cost separately from restoring lookahead.
Ordinary-use transition freshness still needs observation; these numbers do not establish loaded-desktop tails.

## Regression routes

`test_image_decode.py` covers the cap and its single owner, the over-cap reduction for each mode and for several
displays, orientation in both decoders, and refused versus missing files. `test_image_worker_prefetch_batch.py` also
checks reduced batch-to-foreground byte identity for every filter and the `undecodable` mark; `test_image_pipeline.py`
checks that both requests carry the same displays and that the engine forgets only marked sources.
`test_image_quality.py` compares visible FILL sampling to full-resize/crop, bounds severe-reduction detail error,
checks opaque decoding/file retirement and catches offscreen-sized allocations. `test_image_worker_prefetch_batch.py`
compares spawned batch bytes to foreground for all filters/sharpen combinations and checks one decode/batch bounds.
Transport tests reject mismatched quality manifests and reclaim mappings; pipeline tests isolate all six cache
identities. `test_resample_filter_settings.py` and `test_display_tab.py` cover migration and UI round trips.
The maintained image-worker lifecycle harness accepts explicit filter/sharpen and read-only source arguments;
commands live in `Docs/Reference/Harness_Index.md`. The reported source passed the real speculative-worker/parent
consumer path at 3840×2160 and 2560×1440 with Lanczos+sharpen and Hamming, including in-flight shutdown retirement.

Pillow's [filter comparison](https://pillow.readthedocs.io/en/stable/handbook/concepts.html#filters) explains the
quality/cost tradeoffs; its [resize
API](https://pillow.readthedocs.io/en/stable/reference/Image.html#PIL.Image.Image.resize) documents the reduction stage.
[scalepix](https://morgan3d.github.io/quadplay/tools/scalepix.html) documents HQ2x's pixel-art use case.
