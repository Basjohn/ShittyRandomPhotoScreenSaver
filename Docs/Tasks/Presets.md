# Verify window corners, presets and visible speed swing

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for the Settings and Studio window corners that bleed, the preset look work and the Extruded
Bubble speed swing. Corner work continues the Settings corner item with the Studio window and a border-material ring.
Preset work is low priority: two Neon Lake defects and one of Spectrum are listed, and two jobs wait for the operator's
word. A measurement of Extruded Bubble's weak speed swing is not begun.

## Index

- [1B.9 Window borders (corners done 22 Dec)](#1b9-window-borders-corners-done-22-dec)
- [1B.10 Presets (low priority, when nothing more significant waits; the lead judges
  the…](#1b10-presets-low-priority-when-nothing-more-significant-waits-the-lead-judges-the-pixels)
- [1B.10a Extruded Bubble stream and particle response (after the native
  port)](#1b10a-extruded-bubble-stream-and-particle-response-after-the-native-port)

### 1B.9 Window borders (corners done 22 Dec)

- The corners are done for both windows ([how](../Architecture/Settings_Theme_Architecture.md)).
- [ ] The lead decides whether `tools/settings_native_corners.py --qt-scale-factor` (it sets Qt's `QT_SCALE_FACTOR`
  inside the tool process to emulate 100% and 200%) stands as a tool-only use under the no-environment-variables rule.
- [ ] Window border material: the border ring takes 1.7b's border-material treatment (one rule for cards and
  windows), inside the +2 px budget (unused: the border stays 4 px).

### 1B.10 Presets (low priority, when nothing more significant waits; the lead judges the pixels)

**Context**

- Every preset must read as unique and visually impressive; the agent may ask the lead for a feature or architecture a
  better look needs, if it is not wasteful.

- Presets are authored, mutable and exchangeable: this item describes looks, and nothing here or anywhere names, counts
  or pins them.
- The operator's taste for Spectrum (11 Nov, on five of round 1: "are all ghastly ugly"): wide glossy, chrome, capsule,
  grid-on-block and dark-fill looks fail; fine luminous gradients pass; fewer good presets beat a full slot count.
- The Spectrum features and the Bar Gap control are in `Docs/Reference/Visualizer_Reference.md`.
- Every 3D look (operator, 14 Nov): never a near-lens blob (a defocused shell or bubble in front of the camera); the
  lead rejects any still or showcase frame that shows one.

- [ ] Defect: growing a painted Neon Lake grid shifts the picture 0.055-0.11 of a level on average (allowance 0.02);
  `tests/test_neon_terrain_growth.py` only records it in a comment: nothing measures the picture since the Python
  renderer was deleted, so first measure it on the native route. Cause not found (tile alignment, edge clipping and
  mound position ruled out). Root-cause it, with the far-land Water trench below if related.
- [ ] Defect: a river painted with the Water brush in Neon Lake's far land draws as a straight-walled trench, not along
  its path (November, seen on the Python renderer). Reproduce it on the native route:
  `tools/neon_lake_capture.py --preset 1`, each value of `look_river.json` in
  `.artifacts/evidence/visualizers/shockwave_grid/presets/20261114_round1/side_defect_far_water_trench/` given by
  `--set shockwave_grid_NAME=JSON` (the river is its `terrain_paint`), beside `still_river_peak_dark.png` there.
- [ ] Side defect: Rim Glow measures distance to the square edge (`spectrum.frag`, `spectrum_rim_alpha_at`), so it
  facets at rounded tops.
**The operator says whether these still stand** (presets are theirs; nobody starts one before)

- A round over the presets' looks, Spectrum first, then Extruded Bubble, then Neon Lake, with a report after each mode.
- Extruded Bubble: a deep red ocean preset that truly matches
  `Docs/Reference/Extruded_Bubble/Targets/Originals/Preset7Goal.png` (operator, 6 Nov, not urgent). Its last sheet is of
  6 Nov, before the mode was drawn natively ([history](../Historical_Work/Investigation.md), sections 72-73).

### 1B.10a Extruded Bubble stream and particle response (after the native port)

- [ ] **Why Extruded Bubble's speed still swings weakly** (operator, 23 Nov). Measure only; the accepted response is not
  changed. On one recorded passage with a quiet and a loud part, measure the drawn velocity of each layer (the stream
  and its shells, bead chains, wake fizz, snow, ambient specks) against what its own transport asks for. Done when a
  table says which layer does not follow; a mismatch goes to the operator for a ruling. The control path itself is
  known to work; [R-251](../Historical_Bugs/R-251_Extruded_Bubble_Stream_Speed_Range_Was_Attenuated.md) covers the
  narrower repair of the global stream's ends.
