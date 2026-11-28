### Pre-flip reference pack: n52h_fix7_gl_warmcache (6325396de, backend not stated)

Recorded 2026-11-28T18:32:34 to 2026-11-28T18:35:21; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 59.64 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 1870.2}, {'pid': 40664, 'name': 'enshrouded.exe', 'cpu_core_pct': 391.4}, {'pid': 27384, 'name': 'firefox.exe', 'cpu_core_pct': 13.4}, {'pid': 39500, 'name': 'Taskmgr.exe', 'cpu_core_pct': 13.4}, {'pid': 19924, 'name': 'cam_helper.exe', 'cpu_core_pct': 11.1}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crumble/2160p/idle` | 164.3 | 0.9 / 1.2 | 6.0 / 6.5 | 0.0 | 0.00 | 82.7 | 0.522 | 997 / 2003 | n/a |
| `transition/edge_bloom/2160p/idle` | 164.0 | 1.0 / 1.4 | 6.1 / 6.6 | 0.1 | 0.00 | 84.5 | 0.292 | 997 / 1357 | n/a |
| `transition/exploding_tiles/2160p/idle` | 163.8 | 1.0 / 1.3 | 6.1 / 6.6 | 0.0 | 0.00 | 105.1 | 0.593 | 991 / 2014 | n/a |
| `transition/glass_shatter/2160p/idle` | 164.5 | 0.9 / 1.2 | 6.0 / 6.6 | 0.0 | 0.00 | 87.0 | 0.554 | 957 / 1934 | n/a |
| `transition/liquid_lens/2160p/idle` | 164.3 | 0.9 / 1.2 | 6.0 / 6.5 | 0.0 | 0.00 | 77.7 | 0.264 | 1000 / 1281 | n/a |
| `transition/pixel_accretion/2160p/idle` | 162.8 | 1.0 / 1.4 | 6.1 / 6.7 | 0.0 | 0.00 | 92.6 | 0.535 | 974 / 2033 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crumble/2160p/idle` | 6.0 / 6.5 / 18.1 | 10.2 | 0 (> 33.0 ms) | pass |
| `transition/edge_bloom/2160p/idle` | 6.1 / 6.6 / 26.9 | 13.8 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.1 / 6.6 / 22.4 | 17.8 | 0 (> 33.0 ms) | pass |
| `transition/glass_shatter/2160p/idle` | 6.0 / 6.6 / 17.6 | 14.3 | 0 (> 33.0 ms) | pass |
| `transition/liquid_lens/2160p/idle` | 6.0 / 6.5 / 17.6 | 9.9 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 6.1 / 6.7 / 19.0 | 9.5 | 0 (> 33.0 ms) | pass |
