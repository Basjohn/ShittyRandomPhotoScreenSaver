### Pre-flip reference pack: n52h_switch_audit_opengl (f15eb25c4, native-opengl)

Recorded 2026-11-28T20:22:17 to 2026-11-28T20:26:26; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 53.9 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1718.2}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 388.9}, {'pid': 38376, 'name': 'python.exe', 'cpu_core_pct': 104.1}, {'pid': 36108, 'name': 'firefox.exe', 'cpu_core_pct': 22.4}, {'pid': 35360, 'name': 'firefox.exe', 'cpu_core_pct': 20.4}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.4 | 0.8 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 74.3 | 0.218 | 1102 / 1440 | n/a |
| `transition/crumble/2160p/idle` | 164.6 | 0.8 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 77.7 | 0.456 | 1092 / 2119 | n/a |
| `transition/disintegrate/2160p/idle` | 164.0 | 0.8 / 1.0 | 6.0 / 6.5 | 0.1 | 0.00 | 77.0 | 0.399 | 1101 / 1729 | n/a |
| `transition/edge_bloom/2160p/idle` | 164.5 | 0.9 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 75.5 | 0.308 | 1097 / 1524 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.5 | 1.0 / 1.3 | 6.0 / 6.5 | 0.0 | 0.00 | 91.2 | 0.759 | 1066 / 2118 | n/a |
| `transition/glass_shatter/2160p/idle` | 163.5 | 1.0 / 1.2 | 6.0 / 6.7 | 0.1 | 7.52 | 150.9 | 0.586 | 1016 / 2011 | n/a |
| `transition/jigsaw/2160p/idle` | 164.5 | 1.0 / 1.4 | 6.1 / 6.5 | 0.0 | 0.00 | 82.1 | 0.340 | 1088 / 1701 | n/a |
| `transition/liquid_lens/2160p/idle` | 164.4 | 0.9 / 1.1 | 6.0 / 6.5 | 0.0 | 0.00 | 75.0 | 0.242 | 1091 / 1380 | n/a |
| `transition/pixel_accretion/2160p/idle` | 164.3 | 1.0 / 1.2 | 6.1 / 6.5 | 0.0 | 0.00 | 83.8 | 0.575 | 1062 / 2087 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 156.9 | 0.9 / 1.3 | 6.0 / 6.6 | 0.2 | 8.60 | 79.8 | 0.579 | 1089 / 1833 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.5 / 19.4 | 7.2 | 0 (> 33.0 ms) | pass |
| `transition/crumble/2160p/idle` | 6.0 / 6.5 / 22.0 | 22.0 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.0 / 6.5 / 27.1 | 7.8 | 0 (> 33.0 ms) | pass |
| `transition/edge_bloom/2160p/idle` | 6.0 / 6.5 / 20.5 | 8.5 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.5 / 21.3 | 16.3 | 0 (> 33.0 ms) | pass |
| `transition/glass_shatter/2160p/idle` | 6.0 / 6.7 / 70.8 | 11.8 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([70.75]) |
| `transition/jigsaw/2160p/idle` | 6.1 / 6.5 / 18.7 | 8.1 | 0 (> 33.0 ms) | pass |
| `transition/liquid_lens/2160p/idle` | 6.0 / 6.5 / 21.3 | 7.7 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 6.1 / 6.5 / 21.8 | 16.9 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.6 / 305.8 | 8.6 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([305.81]) |
