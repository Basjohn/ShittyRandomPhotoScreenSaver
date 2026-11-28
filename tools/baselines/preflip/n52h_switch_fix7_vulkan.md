### Pre-flip reference pack: n52h_switch_fix7_vulkan (c546fd6e3, native-vulkan)

Recorded 2026-11-28T18:12:51 to 2026-11-28T18:15:03; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P2, 58.04 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1487.7}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 421.8}, {'pid': 27764, 'name': 'python.exe', 'cpu_core_pct': 99.3}, {'pid': 37280, 'name': 'find.exe', 'cpu_core_pct': 92.8}, {'pid': 4, 'name': 'System', 'cpu_core_pct': 39.3}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.5 | 1.7 / 2.2 | 6.0 / 6.8 | 0.0 | 0.00 | 83.1 | 0.418 | 924 / 1299 | n/a |
| `transition/disintegrate/2160p/idle` | 163.9 | 1.6 / 2.1 | 6.0 / 6.8 | 0.0 | 0.00 | 80.5 | 0.671 | 896 / 1558 | n/a |
| `transition/exploding_tiles/2160p/idle` | 163.9 | 1.6 / 2.1 | 6.1 / 6.7 | 0.1 | 0.00 | 91.1 | 1.253 | 853 / 1892 | n/a |
| `transition/jigsaw/2160p/idle` | 164.0 | 1.9 / 2.5 | 6.1 / 6.8 | 0.0 | 0.00 | 95.3 | 0.724 | 892 / 1555 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 163.8 | 1.8 / 2.3 | 6.1 / 6.8 | 0.0 | 0.00 | 87.7 | 0.780 | 889 / 1552 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.8 / 15.0 | 8.2 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.0 / 6.8 / 17.1 | 8.6 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.1 / 6.7 / 28.2 | 15.0 | 0 (> 33.0 ms) | pass |
| `transition/jigsaw/2160p/idle` | 6.1 / 6.8 / 16.5 | 9.9 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.1 / 6.8 / 18.5 | 15.5 | 0 (> 33.0 ms) | pass |
