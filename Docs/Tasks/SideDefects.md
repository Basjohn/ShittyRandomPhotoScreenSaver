# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse, the onboarding media mismatch, stepped edges on
Waveform's ribbons, and glow that shines through Extruded Bubble's glass. The watches with no work owed (a Studio
tooltip failure, a rehearsal probe failure, an Extruded Bubble P repeat frame, an 18 Dec stall pair) are in the
[Watchlist](Watchlist.md).

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **Onboarding media disagree with their generator (20 Dec, box 4 batch 4).** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
- [ ] **Stair-stepped sheet edges on Waveform's ribbons (22 Dec, Visual Auditor, seen on Bead Me Up at 1600x900).** The
      lower edge of a steep sheet shows steps under the rim where a bright strand crosses it. Old and new builds alike.
      Owner: Waveform's ribbon shader, with the bead's next pass.
- [ ] **What glows behind an Extruded Bubble shines through it unbent (22 Dec, found while tracing the stored pixels).**
      The glass adds its own glow to the scene's (`rendering/native/extruded_bubble_program.py`, `transparent`: the
      third output is `additive`), so nothing it covers is dimmed, and the bloom of a glint or ember straight behind a
      bubble lies over it as a soft blue or orange patch. Drawn without the water's own glow the patches are gone. It is
      older than the lens change of 21 Dec (`beca1f025`), which took away the sharp glint that hid it at the frame's
      edges; Night Water's top bubble shows it best. Proposed: dim the glow behind by the glass's cover, whatever order
      the bubbles are drawn in. It changes every preset with bloom behind bubbles, so it wants its own look and the
      operator's word. Evidence `visualizers/extruded_bubble/reactivity_rebaseline/20261222_pixels_cause/`.
