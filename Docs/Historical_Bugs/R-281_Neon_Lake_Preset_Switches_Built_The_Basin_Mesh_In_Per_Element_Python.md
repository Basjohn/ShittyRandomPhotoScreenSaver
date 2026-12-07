# R-281 | Neon Lake preset switches built the basin mesh in per-element Python

**Status:** fixed 7 Dec 2026 (this entry's commit). Owner: `rendering/gl_programs/neon_lake_basin_mesh.py`
(`basin_mesh_vertices`, `basin_mesh_points`, `upload_bytes`), called from `rendering/native/shockwave_grid_program.py`
`meshes()`. Regression bar: `tests/test_neon_lake_basin_mesh_bytes.py` pins the float64 and float32 digests of eleven
test-owned lattices (plain, band, painted corners, an L, scattered tiles at 60x40 and 180x120), taken from the code
before the change.

## Symptom

The operator's 7 Dec run (15:40:41-15:41:09) middle-clicked the Neon Lake card through Custom, Silver Inlet, Red Sun
Desert and Aurora Fjord. Each switch stalled the GUI, and one froze it for 8.2 s. The stall sampler caught 0.2-1.8 s
stalls inside the basin mesh build.

## Cause

Every preset has its own mesh key (its painted reach and extent), so a switch rebuilds the basin mesh. The rebuild is
due; its cost was not. Both the mesh build and its float32 conversion ran element by element in Python on the GUI
thread. At 180x120 cells:

| Preset | Build + conversion before | After |
| --- | --- | --- |
| Red Sun Desert (121 painted tiles, 20.6 MB) | 1233 + 281 ms | 83 ms |
| Aurora Fjord | 432 + 83 ms | 34 ms |
| Silver Inlet | 356 + 55 ms | 25 ms |
| Synthwave (nothing painted) | 221 + 153 ms | 27 ms |

## Fix

Both stages are now NumPy, with the same float64 operations in the same order, so the bytes do not change. Plain and
band lattices are written whole. In the painted-reach path, a cell whose four neighbours share its subdivision is
written as a block of ordinary quads, grouped by subdivision; irregular border cells keep the per-cell code. Each cell
is placed at its row-major offset. The float32 bytes are NumPy's float64-to-float32 cast, which matches
`array('f')`.

An independent differential audit compared the new module against the old one on 1,604 swept and random cases:
lattices from 2x2 to 180x120, odd extents, open and infinite fine rows, and empty, outside, degenerate, overlapping and
random painted tiles. Every float64 and float32 result was byte-identical, and the error paths matched.

## The 8.2 s freeze was not the mesh

The freeze (15:40:47-15:40:55) came during Silver Inlet's hidden activation, which was requested at 15:40:42 while
Custom was showing.

- **Where the time went:** in the operator's frame trace, one Qt Quick frame spent 8.22 s between `afterSynchronizing`
  and the trace's own `beforeRendering` slot. The rest of that frame took 1.6 ms, so the time was spent in the native
  frame driver's `beforeRendering` record. That record runs the activation's warm units, one pipeline create each.
- **The rest of the activation:** it took nine records of 122-8222 ms (14.6 s in all) and completed 177 units.
- **GIL ruled out:** the stall sample shows every Python thread waiting, and the render thread never entered Python.
- **Why the GUI froze:** it waited in its next sync, as in R-180.

Two D1 runs at head on 7 Dec covered every preset, Silver Inlet and Custom included. Both used a copy of the operator's
profile, recorded music, the Usu wallpaper and `d1_run` `mpress` steps. Their longest native records were 147 ms and
10.4 ms.

These were cold driver compiles of pipelines new to the caches. Qt Quick's persisted pipeline cache and the driver's
cache now hold them. A pipeline seen for the first time, after a shader or driver change, can still hold the render
thread for seconds. `Current_Plan.md` step 6 ("First pipeline creates off the render thread") owns that residual.
