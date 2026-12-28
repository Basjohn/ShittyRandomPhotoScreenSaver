### Pre-flip reference pack: n52h_switch_quiet_stacks_opengl (bc0d78ea6, native-opengl)

Recorded 2026-11-28T21:04:44 to 2026-11-28T21:08:31; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- Control 2160p (NVIDIA GeForce RTX 4090/PCIe/SSE2): offscreen Crossfade control n/a ms quiet GPU, admitted None/None.
- First row's conditions: displays on; GPU clock 585.0 MHz, P8, 46.16 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 2241.1}, {'pid': 24792, 'name': 'another program', 'cpu_core_pct': 62.4}, {'pid': 27384, 'name': 'another program', 'cpu_core_pct': 24.1}, {'pid': 19924, 'name': 'another program', 'cpu_core_pct': 9.9}, {'pid': 2220, 'name': 'another program', 'cpu_core_pct': 8.4}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 64.5 | 0.5 / 0.7 | 15.5 / 16.2 | 0.0 | 0.00 | 5.6 | 3.941 | 1029 / 1348 | n/a |
| `transition/crumble/2160p/idle` | 64.5 | 0.5 / 0.7 | 15.5 / 16.2 | 0.0 | 0.00 | 26.1 | 1.448 | 1027 / 2042 | n/a |
| `transition/disintegrate/2160p/idle` | 64.4 | 0.5 / 0.7 | 15.5 / 16.1 | 0.0 | 0.00 | 12.6 | 2.516 | 1030 / 1638 | n/a |
| `transition/edge_bloom/2160p/idle` | 64.6 | 0.5 / 0.7 | 15.5 / 16.1 | 0.3 | 0.00 | 15.4 | 1.533 | 1022 / 1438 | n/a |
| `transition/exploding_tiles/2160p/idle` | 64.7 | 0.5 / 0.7 | 15.4 / 16.1 | 0.2 | 0.00 | 26.4 | 1.645 | 1004 / 2112 | n/a |
| `transition/glass_shatter/2160p/idle` | 64.6 | 0.5 / 0.7 | 15.4 / 16.2 | 0.2 | 0.00 | 24.8 | 1.262 | 971 / 1972 | n/a |
| `transition/jigsaw/2160p/idle` | 64.6 | 0.5 / 0.7 | 15.5 / 16.2 | 0.0 | 0.00 | 11.8 | 1.918 | 1035 / 1633 | n/a |
| `transition/liquid_lens/2160p/idle` | 64.4 | 0.6 / 0.8 | 15.5 / 16.2 | 0.0 | 0.00 | 4.2 | 1.854 | 1027 / 1306 | n/a |
| `transition/pixel_accretion/2160p/idle` | 64.8 | 0.5 / 0.7 | 15.4 / 16.1 | 0.2 | 0.00 | 21.0 | 1.543 | 1004 / 2019 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 62.1 | 0.6 / 0.8 | 15.5 / 16.3 | 0.5 | 8.63 | 25.2 | 1.158 | 1030 / 1763 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 15.5 / 16.2 / 23.8 | 17.9 | 0 (> 33.0 ms) | pass |
| `transition/crumble/2160p/idle` | 15.5 / 16.2 / 21.9 | 16.8 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 15.5 / 16.2 / 22.9 | 18.7 | 0 (> 33.0 ms) | pass |
| `transition/edge_bloom/2160p/idle` | 15.5 / 16.1 / 30.7 | 12.4 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 15.4 / 16.1 / 34.1 | 20.9 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([34.1]) |
| `transition/glass_shatter/2160p/idle` | 15.5 / 16.2 / 33.5 | 19.6 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([33.49]) |
| `transition/jigsaw/2160p/idle` | 15.5 / 16.2 / 19.4 | 19.4 | 0 (> 33.0 ms) | pass |
| `transition/liquid_lens/2160p/idle` | 15.5 / 16.2 / 21.8 | 20.3 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 15.4 / 16.1 / 25.4 | 17.1 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 15.5 / 16.3 / 259.9 | 22.1 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([259.95]) |
