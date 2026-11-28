### Pre-flip reference pack: n52h_fix7_glwarm_volumetric_trace (2d8ac5947, backend not stated)

Recorded 2026-11-28T19:09:50 to 2026-11-28T19:11:19; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2760.0 MHz, P0, 63.18 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1980.9}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 152.1}, {'pid': 30664, 'name': 'python.exe', 'cpu_core_pct': 98.9}, {'pid': 4316, 'name': 'MsMpEng.exe', 'cpu_core_pct': 13.1}, {'pid': 39500, 'name': 'Taskmgr.exe', 'cpu_core_pct': 12.0}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/disintegrate/2160p/idle` | 164.4 | 0.7 / 0.9 | 6.0 / 6.4 | 0.0 | 0.00 | 68.8 | 0.299 | 997 / 1609 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.3 | 0.8 / 1.0 | 6.0 / 6.5 | 0.0 | 0.00 | 85.7 | 0.284 | 961 / 1553 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/disintegrate/2160p/idle` | 6.0 / 6.4 / 15.4 | 8.8 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.5 / 18.9 | 18.9 | 0 (> 33.0 ms) | pass |
