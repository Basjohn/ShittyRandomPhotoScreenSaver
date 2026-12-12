# Verify window corners, presets and visible speed swing

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

### 1B.9 Settings and Studio window corners bleed (continues 1.9)

**Context**

- Measurements, rejected alternatives and the residue no layered window can remove:
  `Docs/Architecture/Settings_Theme_Architecture.md` (native corners).

- [ ] Studio's outer corners to match the visible Settings improvement: UI-1 of
  `Docs/Future_Work/Studio_Corners_Card_Rim_and_Visualizer_Rotate_2026-11-09.md` (its live checklist).
  Do it with this section's corner work, as one owner.

- [ ] Side defect: the Studio window shows only blur (no title bar or content) in native captures by
  `tools/settings_native_corners.py --window studio`; find whether it is the capture setup or the Studio.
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

- [ ] Defect: growing a painted Neon Lake grid shifts the picture 0.055-0.11 of a level on average (allowance
  0.02); `tests/test_neon_terrain_growth.py` holds it as an expected failure. Cause not found (tile alignment,
  edge clipping and mound position ruled out). Root-cause it, with the far-land Water trench below if related.
- [ ] Defect: a river painted with the Water brush in Neon Lake's far land draws as a straight-walled trench, not
  along its path (reproduction: `render_neon_evidence.py stills --preset 1 --look
  .artifacts/evidence/visualizers/shockwave_grid/presets/20261114_round1/side_defect_far_water_trench/look_river.json`).
- [ ] Side defect: Rim Glow measures distance to the square edge (`spectrum.frag:783-785`), so it facets at
  rounded tops.

### 1B.10a Extruded Bubble stream and particle response (after the native port)

- [~] Awaiting validation. Measure only, with accepted response held fixed. **Investigate the remaining weak speed swing after N5.6** (operator, 23 Nov). Isolate the visible
  population first. Compare the global stream and shell transport with bead chains, wake fizz, snow
  and ambient specks on the same recorded passage. Measure each active layer's velocity through quiet and
  loud input against its own transport owner, then record any mismatch for a separate operator ruling.
  - The historical bundle `logs/evidence_chest/logs8acd9d88e9.zip` (absent locally) recorded the 22:46 Studio edits and preset save.
    Its Studio and timing logs establish the control path. The visible layer and achieved velocity remain
    unmeasured. [R-251](../Historical_Bugs/R-251_Extruded_Bubble_Stream_Speed_Range_Was_Attenuated.md) covers
    the narrower global-stream endpoint repair.
