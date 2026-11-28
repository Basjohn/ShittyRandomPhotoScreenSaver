### Pre-flip reference pack: n52h_switch_quiet_stacks_vulkan (bc0d78ea6, native-vulkan)

Recorded 2026-11-28T21:08:32 to 2026-11-28T21:10:33; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 210.0 MHz, P0, 47.07 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 2298.8}, {'pid': 19924, 'name': 'cam_helper.exe', 'cpu_core_pct': 11.5}, {'pid': 35360, 'name': 'firefox.exe', 'cpu_core_pct': 7.7}, {'pid': 39500, 'name': 'Taskmgr.exe', 'cpu_core_pct': 6.4}, {'pid': 24792, 'name': 'firefox.exe', 'cpu_core_pct': 5.1}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.4 | 0.7 / 1.0 | 6.0 / 6.3 | 0.0 | 0.00 | 55.8 | 1.015 | 945 / 1317 | n/a |
| `transition/disintegrate/2160p/idle` | 164.5 | 0.7 / 1.1 | 6.0 / 6.3 | 0.0 | 0.00 | 67.1 | 1.271 | 947 / 1670 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.7 | 0.8 / 1.1 | 6.0 / 6.3 | 0.0 | 0.00 | 75.4 | 1.207 | 854 / 1888 | n/a |
| `transition/jigsaw/2160p/idle` | 164.6 | 0.8 / 1.2 | 6.1 / 6.4 | 0.0 | 0.00 | 55.3 | 1.246 | 923 / 1583 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 163.9 | 0.7 / 1.0 | 6.0 / 6.3 | 0.0 | 0.00 | 68.2 | 1.313 | 920 / 1580 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.3 / 18.8 | 18.6 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.0 / 6.3 / 18.9 | 18.9 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.3 / 19.7 | 10.1 | 0 (> 33.0 ms) | pass |
| `transition/jigsaw/2160p/idle` | 6.1 / 6.4 / 20.0 | 20.0 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.3 / 24.9 | 23.3 | 0 (> 33.0 ms) | pass |
