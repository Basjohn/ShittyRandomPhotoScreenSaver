### Pre-flip reference pack: n52h_fix7_ab_b_render_cache (5730ef3ba, native-opengl)

Recorded 2026-11-28T19:37:42 to 2026-11-28T19:41:30; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2760.0 MHz, P0, 64.98 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 2123.9}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 140.3}, {'pid': 35360, 'name': 'firefox.exe', 'cpu_core_pct': 14.6}, {'pid': 18888, 'name': 'firefox.exe', 'cpu_core_pct': 12.5}, {'pid': 2220, 'name': 'firefox.exe', 'cpu_core_pct': 11.4}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.4 | 0.0 | 0.00 | 73.8 | 0.244 | 1004 / 1337 | n/a |
| `transition/crumble/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.1 / 6.5 | 0.0 | 0.00 | 148.3 | 0.745 | 1009 / 2022 | n/a |
| `transition/disintegrate/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.5 | 0.0 | 0.00 | 73.4 | 0.454 | 1008 / 1630 | n/a |
| `transition/edge_bloom/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.4 | 0.0 | 0.00 | 67.0 | 0.312 | 994 / 1390 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.8 | 0.8 / 1.1 | 6.1 / 6.6 | 0.0 | 0.00 | 158.7 | 0.763 | 980 / 2083 | n/a |
| `transition/glass_shatter/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.6 | 0.0 | 0.00 | 144.1 | 0.583 | 939 / 1949 | n/a |
| `transition/jigsaw/2160p/idle` | 164.9 | 0.9 / 1.2 | 6.0 / 6.5 | 0.0 | 0.00 | 83.0 | 0.372 | 1007 / 1610 | n/a |
| `transition/liquid_lens/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.1 / 6.4 | 0.0 | 0.00 | 71.7 | 0.289 | 998 / 1273 | n/a |
| `transition/pixel_accretion/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.1 / 6.5 | 0.0 | 0.00 | 141.8 | 0.660 | 987 / 1992 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.5 | 0.0 | 0.00 | 76.9 | 0.459 | 997 / 1734 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.4 / 15.8 | 15.8 | 0 (> 33.0 ms) | pass |
| `transition/crumble/2160p/idle` | 6.1 / 6.5 / 34.5 | 34.5 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([34.49]) |
| `transition/disintegrate/2160p/idle` | 6.0 / 6.5 / 21.0 | 21.0 | 0 (> 33.0 ms) | pass |
| `transition/edge_bloom/2160p/idle` | 6.0 / 6.4 / 20.9 | 20.9 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.1 / 6.6 / 28.2 | 28.2 | 0 (> 33.0 ms) | pass |
| `transition/glass_shatter/2160p/idle` | 6.0 / 6.6 / 23.0 | 23.0 | 0 (> 33.0 ms) | pass |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.5 / 21.8 | 21.8 | 0 (> 33.0 ms) | pass |
| `transition/liquid_lens/2160p/idle` | 6.1 / 6.4 / 18.7 | 18.7 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 6.1 / 6.5 / 21.0 | 21.0 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.5 / 22.2 | 22.2 | 0 (> 33.0 ms) | pass |
