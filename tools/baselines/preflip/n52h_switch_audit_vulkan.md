### Pre-flip reference pack: n52h_switch_audit_vulkan (f15eb25c4, native-vulkan)

Recorded 2026-11-28T20:26:27 to 2026-11-28T20:28:33; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 57.16 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1882.2}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 357.1}, {'pid': 39500, 'name': 'Taskmgr.exe', 'cpu_core_pct': 12.7}, {'pid': 19924, 'name': 'cam_helper.exe', 'cpu_core_pct': 10.4}, {'pid': 18888, 'name': 'firefox.exe', 'cpu_core_pct': 8.1}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.5 | 1.4 / 1.9 | 6.0 / 6.6 | 0.0 | 0.00 | 75.0 | 0.961 | 913 / 1350 | n/a |
| `transition/disintegrate/2160p/idle` | 157.3 | 1.4 / 1.9 | 6.1 / 6.7 | 0.2 | 9.25 | 74.2 | 0.658 | 913 / 1638 | n/a |
| `transition/exploding_tiles/2160p/idle` | 163.9 | 1.4 / 1.8 | 6.0 / 6.6 | 0.0 | 0.00 | 79.1 | 0.750 | 850 / 1886 | n/a |
| `transition/jigsaw/2160p/idle` | 164.7 | 1.6 / 2.0 | 6.0 / 6.6 | 0.0 | 0.00 | 85.8 | 1.684 | 888 / 1548 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.1 | 1.4 / 1.8 | 6.1 / 6.6 | 0.0 | 0.00 | 81.7 | 0.662 | 885 / 1546 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.6 / 18.2 | 8.0 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.1 / 6.7 / 255.7 | 6.3 | 2 (> 33.0 ms) | fail: 2 gap(s) over 33 ms ([37.37, 255.66]) |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.6 / 19.3 | 11.4 | 0 (> 33.0 ms) | pass |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.6 / 13.2 | 7.2 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.1 / 6.6 / 15.1 | 11.2 | 0 (> 33.0 ms) | pass |
