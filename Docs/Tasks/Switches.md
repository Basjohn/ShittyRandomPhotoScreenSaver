# Step 6. Attribute first-entry stalls

[Return to the live plan](../../Current_Plan.md) · Temporary checklist

## Summary

The temporary checklist for step 6: stalls at a mode's first entry, and at a hover Rotate outside Edit. It asks that
Waveform's floor decode and Neon Lake's basin mesh be moved off the GUI edge at their owners, proved by the longest GUI
stall before and after on Display 1, and that a cached copy of the basin mesh be dropped or slimmed. Cadence, swap
interval and the Quick pacer stay untouched.

## Index

- [Checks](#checks)

## Checks

- [ ] The first-entry resource work on the GUI edge: Waveform's floor PNG/slope decode and Shockwave Grid's basin
     mesh (83 ms at most, R-281). Move each off the GUI edge at its owner and prove the switch's longest GUI stall
     before and after on D1 (`live_check_mode_switch.py`). Cadence, swap interval and the Quick pacer remain untouched.
     Also at its owner (attribution of 11 Nov, evidence
     `native_core/20261111_attribution/neon_main_memory_traced.json`): `basin_mesh_vertices`' `@lru_cache(maxsize=8)`
     keeps the basin's triangle coordinates as Python tuples after the upload (22.57 MB at the Guided Setup preview's
     189 x 126 cells, plus 1.90 MB for `basin_mesh_points`; 23.69 and 30.29 MB for the larger painted-reach keys, up to
     eight kept); the renderer already holds the uploaded mesh, so the cache saves nothing per frame: drop it, keep one
     entry, or build a float32 array the upload takes directly.

- [ ] **Hover Rotate outside Edit blocks the GUI thread 160-180 ms a click** (30 Nov, the operator's session; the code
      is unchanged on 16 Dec, not measured again). `_rotate_quick_visualizer_outside_edit` (`engine/display_manager.py`)
      ends its session through `QuickCustomLayoutOwner`'s save, which commits the whole widget map and re-applies every
      widget's input state. Commit only the Visualizer's changed geometry and touch only its input state. Measure the
      click on D1 before and after; Rotate must still be one committed change with no Edit chrome.
- [ ] Measure the first visit to each mode after a Settings change again (30 Nov: about 55 ms of GUI time, 37 of it
      normalisation); a visit after that costs about 5.

The latest D1 switch figures are in [Shared runtime and mode
switching](Performance.md#shared-runtime-and-mode-switching).
