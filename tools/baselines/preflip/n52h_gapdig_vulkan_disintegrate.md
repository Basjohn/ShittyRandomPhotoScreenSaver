### Pre-flip reference pack: n52h_gapdig_vulkan_disintegrate (f15eb25c4, native-vulkan)

Recorded 2026-11-28T20:36:13 to 2026-11-28T20:38:27; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 60.96 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1910.9}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 371.6}, {'pid': 35360, 'name': 'firefox.exe', 'cpu_core_pct': 14.3}, {'pid': 9288, 'name': 'firefox.exe', 'cpu_core_pct': 13.4}, {'pid': 19924, 'name': 'cam_helper.exe', 'cpu_core_pct': 10.5}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/disintegrate/2160p/idle` | 164.4 | 1.3 / 1.7 | 6.1 / 6.6 | 0.0 | 0.00 | 79.0 | 0.757 | 846 / 1505 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/disintegrate/2160p/idle` | 6.1 / 6.6 / 13.9 | 11.3 | 0 (> 33.0 ms) | pass |
