# Verify window corners, presets and visible speed swing

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for the Settings and Studio window corners that bleed, the preset look work and the Extruded
Bubble speed swing. Corner work continues the Settings corner item with the Studio window and a border-material ring.
Preset work is low priority and judged by the lead on pixels; two Neon Lake defects are listed, and a measure-only
investigation of the weak Extruded Bubble speed swing awaits validation.

## Index

- [1B.9 Window borders (corners done 22 Dec)](#1b9-window-borders-corners-done-22-dec)
- [1B.10 Presets (low priority, when nothing more significant waits; the lead judges
  the…](#1b10-presets-low-priority-when-nothing-more-significant-waits-the-lead-judges-the-pixels)
- [1B.10a Extruded Bubble stream and particle response (after the native
  port)](#1b10a-extruded-bubble-stream-and-particle-response-after-the-native-port)

### 1B.9 Window borders (corners done 22 Dec)

- The corners are done for both windows ([1.9](Materials.md#19-settings-and-studio-window-corners)); the Studio's native
  captures work again.
- [ ] The lead decides whether `tools/settings_native_corners.py --qt-scale-factor` (it sets Qt's `QT_SCALE_FACTOR`
  inside the tool process to emulate 100% and 200%) stands as a tool-only use under the no-environment-variables rule.
- [ ] Window border material: the border ring takes 1.7b's border-material treatment (one rule for cards and
  windows), inside the +2 px budget (unused: the border stays 4 px).

### 1B.10 Presets (low priority, when nothing more significant waits; the lead judges the pixels)

**Context**

- Every preset must read as unique and visually impressive; the agent may ask the lead for a feature or architecture a
  better look needs, if it is not wasteful.
- Order: Spectrum, then Extruded Bubble, then Neon Lake; the agent reports after each mode for the lead's pixel review.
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
- [ ] Defect: a river painted with the Water brush in Neon Lake's far land draws as a straight-walled trench, not
  along its path (reproduction: `render_neon_evidence.py stills --preset 1 --look
  .artifacts/evidence/visualizers/shockwave_grid/presets/20261114_round1/side_defect_far_water_trench/look_river.json`).
- [ ] Side defect: Rim Glow measures distance to the square edge (`spectrum.frag`, `spectrum_rim_alpha_at`), so it
  facets at rounded tops.

### 1B.10a Extruded Bubble stream and particle response (after the native port)

- [~] Awaiting validation. Measure only, with accepted response held fixed. **Investigate the remaining weak speed swing
  after N5.6** (operator, 23 Nov). Isolate the visible population first. Compare the global stream and shell transport
  with bead chains, wake fizz, snow and ambient specks on the same recorded passage. Measure each active layer's
  velocity through quiet and loud input against its own transport owner, then record any mismatch for a separate
  operator ruling.
  - The historical bundle `logs/evidence_chest/logs8acd9d88e9.zip` (absent locally) recorded the 22:46 Studio edits and
    preset save. Its Studio and timing logs establish the control path. The visible layer and achieved velocity remain
    unmeasured. [R-251](../Historical_Bugs/R-251_Extruded_Bubble_Stream_Speed_Range_Was_Attenuated.md) covers the
    narrower global-stream endpoint repair.
