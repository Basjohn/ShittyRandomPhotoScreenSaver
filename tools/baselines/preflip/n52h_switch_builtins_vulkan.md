### Pre-flip reference pack: n52h_switch_builtins_vulkan (ac1ad3ee0, native-vulkan)

Recorded 2026-11-28T19:46:57 to 2026-11-28T19:49:01; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2760.0 MHz, P0, 63.61 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 2008.8}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 129.1}, {'pid': 27640, 'name': 'python.exe', 'cpu_core_pct': 80.5}, {'pid': 2064, 'name': 'dwm.exe', 'cpu_core_pct': 15.2}, {'pid': 27132, 'name': 'firefox.exe', 'cpu_core_pct': 12.1}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.8 | 1.2 / 1.5 | 6.1 / 6.5 | 0.0 | 0.00 | 53.8 | 0.309 | 908 / 1274 | n/a |
| `transition/disintegrate/2160p/idle` | 164.6 | 1.2 / 1.5 | 6.1 / 6.5 | 0.0 | 0.00 | 76.2 | 0.595 | 908 / 1561 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.4 | 1.2 / 1.6 | 6.0 / 6.5 | 0.1 | 0.00 | 65.1 | 1.002 | 870 / 1901 | n/a |
| `transition/jigsaw/2160p/idle` | 164.5 | 1.4 / 1.8 | 6.0 / 6.6 | 0.0 | 0.00 | 90.2 | 0.453 | 907 / 1562 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.6 | 1.1 / 1.5 | 6.0 / 6.5 | 0.0 | 0.00 | 72.5 | 0.504 | 901 / 1572 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.1 / 6.5 / 19.1 | 16.9 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.1 / 6.5 / 17.7 | 17.7 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.5 / 25.7 | 25.2 | 0 (> 33.0 ms) | pass |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.6 / 21.0 | 18.7 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.5 / 21.0 | 21.0 | 0 (> 33.0 ms) | pass |
