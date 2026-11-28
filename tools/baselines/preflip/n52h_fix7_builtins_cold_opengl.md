### Pre-flip reference pack: n52h_fix7_builtins_cold_opengl (2c39bf62f, native-opengl)

Recorded 2026-11-28T19:26:07 to 2026-11-28T19:30:00; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 56.79 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1902.6}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 380.1}, {'pid': 39500, 'name': 'Taskmgr.exe', 'cpu_core_pct': 9.4}, {'pid': 9288, 'name': 'firefox.exe', 'cpu_core_pct': 8.4}, {'pid': 18888, 'name': 'firefox.exe', 'cpu_core_pct': 8.4}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.9 | 0.9 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 76.5 | 0.220 | 1036 / 1355 | n/a |
| `transition/crumble/2160p/idle` | 164.9 | 0.9 / 1.1 | 6.1 / 6.7 | 0.0 | 0.00 | 111.5 | 0.480 | 1032 / 2071 | n/a |
| `transition/disintegrate/2160p/idle` | 164.8 | 0.9 / 1.1 | 6.0 / 6.7 | 0.0 | 0.00 | 83.5 | 0.329 | 1044 / 1687 | n/a |
| `transition/edge_bloom/2160p/idle` | 164.7 | 0.9 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 73.0 | 0.295 | 1079 / 1484 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.7 | 0.9 / 1.2 | 6.0 / 6.7 | 0.0 | 0.00 | 131.8 | 0.508 | 1045 / 2124 | n/a |
| `transition/glass_shatter/2160p/idle` | 164.8 | 0.9 / 1.1 | 6.0 / 6.6 | 0.0 | 0.00 | 135.9 | 0.451 | 1010 / 1997 | n/a |
| `transition/jigsaw/2160p/idle` | 164.8 | 1.1 / 1.4 | 6.0 / 6.7 | 0.0 | 0.00 | 95.0 | 0.339 | 1032 / 1675 | n/a |
| `transition/liquid_lens/2160p/idle` | 164.9 | 0.9 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 80.7 | 0.263 | 1069 / 1353 | n/a |
| `transition/pixel_accretion/2160p/idle` | 164.9 | 0.9 / 1.1 | 6.0 / 6.6 | 0.0 | 0.00 | 127.3 | 0.452 | 1061 / 2112 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.8 | 0.9 / 1.1 | 6.0 / 6.7 | 0.0 | 0.00 | 93.0 | 0.379 | 1048 / 1763 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.5 / 16.2 | 16.2 | 0 (> 33.0 ms) | pass |
| `transition/crumble/2160p/idle` | 6.1 / 6.7 / 48.8 | 48.8 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([48.82]) |
| `transition/disintegrate/2160p/idle` | 6.0 / 6.7 / 46.1 | 46.1 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([46.14]) |
| `transition/edge_bloom/2160p/idle` | 6.0 / 6.5 / 51.0 | 51.0 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([50.95]) |
| `transition/exploding_tiles/2160p/idle` | 6.1 / 6.7 / 70.5 | 70.5 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([70.47]) |
| `transition/glass_shatter/2160p/idle` | 6.0 / 6.6 / 81.6 | 81.6 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([81.64]) |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.7 / 39.5 | 39.5 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([39.55]) |
| `transition/liquid_lens/2160p/idle` | 6.0 / 6.5 / 28.1 | 28.1 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 6.0 / 6.6 / 26.1 | 26.1 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.7 / 63.7 | 63.7 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([63.72]) |
