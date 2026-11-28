### Pre-flip reference pack: n52h_switch_fix7_opengl (c546fd6e3, native-opengl)

Recorded 2026-11-28T18:10:38 to 2026-11-28T18:12:50; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P2, 57.47 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1637.6}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 377.4}, {'pid': 27764, 'name': 'python.exe', 'cpu_core_pct': 100.5}, {'pid': 37280, 'name': 'find.exe', 'cpu_core_pct': 93.0}, {'pid': 4, 'name': 'System', 'cpu_core_pct': 23.1}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.6 | 1.0 / 1.3 | 6.0 / 6.5 | 0.1 | 0.00 | 88.7 | 0.255 | 975 / 1298 | n/a |
| `transition/disintegrate/2160p/idle` | 164.4 | 1.0 / 1.2 | 6.1 / 6.5 | 0.0 | 0.00 | 88.5 | 0.592 | 967 / 1579 | n/a |
| `transition/exploding_tiles/2160p/idle` | 163.3 | 1.0 / 1.3 | 6.0 / 6.7 | 0.1 | 0.00 | 91.1 | 0.699 | 924 / 1952 | n/a |
| `transition/jigsaw/2160p/idle` | 164.0 | 1.1 / 1.5 | 6.0 / 6.5 | 0.1 | 0.00 | 91.2 | 0.447 | 971 / 1565 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.2 | 1.0 / 1.2 | 6.0 / 6.5 | 0.1 | 0.00 | 91.5 | 0.537 | 965 / 1627 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.5 / 27.0 | 4.7 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.1 / 6.5 / 39.3 | 39.3 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([39.32]) |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.7 / 118.2 | 118.2 | 2 (> 33.0 ms) | fail: 2 gap(s) over 33 ms ([118.25, 34.14]) |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.5 / 32.4 | 30.3 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.0 / 6.5 / 67.0 | 67.0 | 2 (> 33.0 ms) | fail: 2 gap(s) over 33 ms ([67.03, 38.14]) |
