### Pre-flip reference pack: n52h_feedcommit_after_opengl (5ee249a91, native-opengl)

Recorded 2026-11-28T21:32:12 to 2026-11-28T21:35:52; load none (idle); clip `anything_mixed2.jsonl`; wallpaper `D:\Temp\Scratch\SRPSS\wallpaper_usu`. Invisible saver, recorded music, `--noupdates`. Compare within a session and control-relative (the control row below).

- First row's conditions: displays on; GPU clock 2775.0 MHz, P0, 59.98 C; busiest other processes by CPU [{'pid': 0, 'name': 'System Idle Process', 'cpu_core_pct': 2018.3}, {'pid': 40688, 'name': 'another program', 'cpu_core_pct': 126.3}, {'pid': 40952, 'name': 'python.exe', 'cpu_core_pct': 100.4}, {'pid': 2064, 'name': 'dwm.exe', 'cpu_core_pct': 18.1}, {'pid': 35360, 'name': 'another program', 'cpu_core_pct': 8.3}].

| Row | fps | render med / p90 ms | swap gap med / p90 ms | late % | hitches/min | CPU % core | GPU ms/frame | RSS / private MB | first 2 s frames |
|---|---|---|---|---|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.0 / 6.4 | 0.0 | 0.00 | 73.1 | 0.224 | 995 / 1353 | n/a |
| `transition/crumble/2160p/idle` | 164.8 | 0.8 / 1.0 | 6.0 / 6.5 | 0.0 | 0.00 | 144.6 | 0.650 | 1002 / 2054 | n/a |
| `transition/disintegrate/2160p/idle` | 164.7 | 0.8 / 1.1 | 6.1 / 6.5 | 0.0 | 0.00 | 81.0 | 0.554 | 995 / 1642 | n/a |
| `transition/edge_bloom/2160p/idle` | 164.6 | 0.8 / 1.0 | 6.0 / 6.4 | 0.0 | 0.00 | 78.4 | 0.313 | 985 / 1346 | n/a |
| `transition/exploding_tiles/2160p/idle` | 164.6 | 0.9 / 1.2 | 6.0 / 6.5 | 0.1 | 0.00 | 155.7 | 0.813 | 1008 / 2046 | n/a |
| `transition/glass_shatter/2160p/idle` | 164.4 | 0.9 / 1.1 | 6.0 / 6.6 | 0.1 | 0.00 | 146.1 | 0.726 | 933 / 1945 | n/a |
| `transition/jigsaw/2160p/idle` | 164.8 | 1.0 / 1.3 | 6.0 / 6.5 | 0.0 | 0.00 | 89.7 | 0.441 | 999 / 1671 | n/a |
| `transition/liquid_lens/2160p/idle` | 164.9 | 0.8 / 1.0 | 6.1 / 6.4 | 0.0 | 0.00 | 73.6 | 0.289 | 991 / 1349 | n/a |
| `transition/pixel_accretion/2160p/idle` | 164.8 | 0.8 / 1.1 | 6.1 / 6.5 | 0.0 | 0.00 | 153.5 | 0.751 | 1008 / 2019 | n/a |
| `transition/volumetric_dissolve/2160p/idle` | 164.6 | 0.8 / 1.0 | 6.1 / 6.6 | 0.1 | 0.00 | 78.6 | 0.499 | 1005 / 1743 | n/a |

Transition runs' hitch figures (the render thread's frame gaps inside the run; handover and reveal outside it; the first frame from the run's start):

| Row | gap med / p90 / max ms | first frame ms | gaps over limit | verdict |
|---|---|---|---|---|
| `transition/crossfade/2160p/idle` | 6.0 / 6.4 / 14.9 | 3.3 | 0 (> 33.0 ms) | pass |
| `transition/crumble/2160p/idle` | 6.0 / 6.5 / 20.6 | 20.6 | 0 (> 33.0 ms) | pass |
| `transition/disintegrate/2160p/idle` | 6.1 / 6.5 / 23.2 | 12.5 | 0 (> 33.0 ms) | pass |
| `transition/edge_bloom/2160p/idle` | 6.0 / 6.4 / 17.1 | 10.1 | 0 (> 33.0 ms) | pass |
| `transition/exploding_tiles/2160p/idle` | 6.0 / 6.6 / 26.6 | 18.3 | 0 (> 33.0 ms) | pass |
| `transition/glass_shatter/2160p/idle` | 6.0 / 6.6 / 37.4 | 15.1 | 1 (> 33.0 ms) | fail: 1 gap(s) over 33 ms ([37.38]) |
| `transition/jigsaw/2160p/idle` | 6.0 / 6.5 / 20.2 | 8.9 | 0 (> 33.0 ms) | pass |
| `transition/liquid_lens/2160p/idle` | 6.1 / 6.4 / 14.2 | 4.9 | 0 (> 33.0 ms) | pass |
| `transition/pixel_accretion/2160p/idle` | 6.1 / 6.5 / 19.4 | 9.1 | 0 (> 33.0 ms) | pass |
| `transition/volumetric_dissolve/2160p/idle` | 6.1 / 6.6 / 25.3 | 22.1 | 0 (> 33.0 ms) | pass |
