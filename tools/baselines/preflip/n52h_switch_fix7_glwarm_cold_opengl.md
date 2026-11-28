### Pre-flip reference pack: n52h_switch_fix7_glwarm_cold_opengl (2d8ac5947, native-opengl)

Recorded 2026-11-28T19:00:57 to 2026-11-28T19:04:44; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 59.04 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 2114.7}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 147.3}, {'pid': 2064, 'name': 'dwm.exe', 'cpu_core_pct': 14.7}, {'pid': 19924, 'name': 'cam_helper.exe', 'cpu_core_pct': 11.0}, {'pid': 35360, 'name': 'firefox.exe', 'cpu_core_pct': 10.0}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 163.6 | 1.5 / 2.5 | 6.0 / 7.3 | 0.1 | 0.00 | 124.1 | 0.227 | 1012 / 1382 | n/a |
| `transition/crumble/2160p/idle` | 164.5 | 0.8 / 1.1 | 6.0 / 6.6 | 0.0 | 0.00 | 80.2 | 0.717 | 1024 / 2090 | n/a |
| `transition/disintegrate/2160p/idle` | 164.9 | 0.9 / 1.1 | 6.0 / 6.6 | 0.0 | 0.00 | 87.1 | 0.529 | 1020 / 1676 | n/a |
| `transition/edge_bloom/2160p/idle` | 164.7 | 0.9 / 1.2 | 6.0 / 6.6 | 0.0 | 0.00 | 78.5 | 0.311 | 1049 / 1468 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.9 | 0.9 / 1.2 | 6.0 / 6.6 | 0.0 | 0.00 | 147.9 | 0.814 | 1029 / 2056 | n/a |
| `transition/glass_shatter/2160p/idle` | 164.3 | 0.9 / 1.1 | 6.0 / 6.6 | 0.1 | 0.00 | 139.2 | 0.769 | 987 / 1987 | n/a |
| `transition/jigsaw/2160p/idle` | 164.9 | 1.0 / 1.4 | 6.0 / 6.6 | 0.0 | 0.00 | 96.5 | 0.431 | 1062 / 1671 | n/a |
| `transition/liquid_lens/2160p/idle` | 165.0 | 0.9 / 1.3 | 6.0 / 6.5 | 0.0 | 0.00 | 81.3 | 0.286 | 1054 / 1347 | n/a |
| `transition/pixel_accretion/2160p/idle` | 164.9 | 0.9 / 1.1 | 6.1 / 6.6 | 0.0 | 0.00 | 141.8 | 0.639 | 1039 / 2039 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 158.8 | 0.9 / 1.2 | 6.0 / 6.6 | 0.1 | 8.65 | 88.3 | 0.482 | 1046 / 1774 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 7.3 / 25.6 | 22.7 | 0 (> 33.0 ms) | pass |
| `transition/crumble/2160p/idle` | 6.0 / 6.6 / 21.7 | 21.7 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.0 / 6.6 / 46.7 | 46.7 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([46.73]) |
| `transition/edge_bloom/2160p/idle` | 6.0 / 6.6 / 39.4 | 39.4 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([39.35]) |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.6 / 137.9 | 137.9 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([137.91]) |
| `transition/glass_shatter/2160p/idle` | 6.0 / 6.7 / 56.0 | 56.0 | 2 (> 33.0 ms) | fail: 2 gap(s) over 33 ms ([55.97, 38.29]) |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.6 / 21.0 | 21.0 | 0 (> 33.0 ms) | pass |
| `transition/liquid_lens/2160p/idle` | 6.0 / 6.5 / 21.9 | 21.9 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 6.1 / 6.6 / 21.0 | 21.0 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.6 / 238.6 | 42.3 | 2 (> 33.0 ms) | fail: 2 gap(s) over 33 ms ([42.32, 238.6]) |
