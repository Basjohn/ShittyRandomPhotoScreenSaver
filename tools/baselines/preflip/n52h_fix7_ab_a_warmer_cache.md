### Pre-flip reference pack: n52h_fix7_ab_a_warmer_cache (5730ef3ba, native-opengl)

Recorded 2026-11-28T19:33:33 to 2026-11-28T19:37:20; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 61.84 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 2119.0}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 125.8}, {'pid': 4, 'name': 'System', 'cpu_core_pct': 20.3}, {'pid': 2064, 'name': 'dwm.exe', 'cpu_core_pct': 18.1}, {'pid': 35360, 'name': 'firefox.exe', 'cpu_core_pct': 12.7}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 165.0 | 0.8 / 1.0 | 6.1 / 6.4 | 0.0 | 0.00 | 74.3 | 0.239 | 1015 / 1340 | n/a |
| `transition/crumble/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.6 | 0.0 | 0.00 | 93.5 | 0.697 | 1008 / 2022 | n/a |
| `transition/disintegrate/2160p/idle` | 164.9 | 0.8 / 1.1 | 6.0 / 6.6 | 0.0 | 0.00 | 87.1 | 0.539 | 1019 / 1632 | n/a |
| `transition/edge_bloom/2160p/idle` | 164.7 | 0.8 / 1.0 | 6.0 / 6.4 | 0.0 | 0.00 | 74.2 | 0.311 | 1013 / 1363 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.8 | 0.9 / 1.2 | 6.0 / 6.6 | 0.0 | 0.00 | 111.1 | 0.749 | 996 / 2041 | n/a |
| `transition/glass_shatter/2160p/idle` | 164.7 | 0.9 / 1.1 | 6.0 / 6.6 | 0.0 | 0.00 | 97.4 | 0.809 | 962 / 1961 | n/a |
| `transition/jigsaw/2160p/idle` | 164.9 | 0.9 / 1.2 | 6.0 / 6.5 | 0.0 | 0.00 | 80.7 | 0.389 | 1017 / 1656 | n/a |
| `transition/liquid_lens/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.4 | 0.0 | 0.00 | 71.0 | 0.295 | 1009 / 1336 | n/a |
| `transition/pixel_accretion/2160p/idle` | 164.9 | 0.9 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 95.7 | 0.745 | 996 / 2009 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.6 | 0.0 | 0.00 | 77.5 | 0.462 | 1018 / 1745 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.1 / 6.4 / 15.3 | 15.3 | 0 (> 33.0 ms) | pass |
| `transition/crumble/2160p/idle` | 6.0 / 6.6 / 23.3 | 23.3 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.0 / 6.6 / 18.4 | 18.4 | 0 (> 33.0 ms) | pass |
| `transition/edge_bloom/2160p/idle` | 6.0 / 6.4 / 19.9 | 19.9 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.6 / 29.0 | 29.0 | 0 (> 33.0 ms) | pass |
| `transition/glass_shatter/2160p/idle` | 6.0 / 6.6 / 24.3 | 24.3 | 0 (> 33.0 ms) | pass |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.5 / 20.2 | 20.2 | 0 (> 33.0 ms) | pass |
| `transition/liquid_lens/2160p/idle` | 6.0 / 6.4 / 16.9 | 16.9 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 6.1 / 6.6 / 20.3 | 20.3 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.6 / 22.1 | 22.1 | 0 (> 33.0 ms) | pass |
