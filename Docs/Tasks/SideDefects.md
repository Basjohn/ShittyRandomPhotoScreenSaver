# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse, the onboarding media mismatch and stepped edges on
Waveform's ribbons and dashes on Extruded Bubble's single shells are open; its spikes on fused shells and glow that
shone through its glass are closed. The watches with no work owed (a Studio tooltip failure, a rehearsal probe failure,
an Extruded Bubble P repeat frame, an 18 Dec stall pair) are in the [Watchlist](Watchlist.md).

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
- [x] **Thin bright spikes on fused Extruded Bubbles near the eye (closed 22 Dec).** They are the lit glass's own small
      points (`litGlassLight`: the rim's embers and the face's glimmer), laid out by the view-space normal's x and y. On
      a large shell far off the axis, and in the neck between two, that place all but stands still from one pixel to the
      next one way, and a round point is drawn out into a line. A fused formation whose shell is over about 90 pixels in
      radius now asks how far the normal moves on (`glassRoundness`, `extruded_bubble_glass_glsl.py`) and shows no point
      where it would be a spike. Presets 1 to 11 at three moments of 1920x1080: 27 of 33 pictures the same to the bit,
      the other six (3, 6 and 10, a formation close by) changed only there.
- [ ] **The same points on single shells far off the axis are short dashes (found 22 Dec with the spikes).** Same cause;
      it is not the lanterns' light: `litGlassLight` in
      `extruded_bubble_shade_glsl.py` (`embers`, `glimmer`), which a single shell draws with `glassRound` at 1. Left
      alone, for its cure moves every lit preset's points: lay them out across the view ray, as `clearGlass` does
      its glints. Owner: Extruded Bubble's glass, with its next pass.
- [x] **What glows behind an Extruded Bubble shone through it unbent (found and closed 22 Dec).** The glass only added
      its own glow to the scene's, so nothing it covered was dimmed: the bloom of a glint or ember straight behind a
      bubble lay over it as a soft blue or orange patch, where the glass itself shows that glint bent and elsewhere. It
      was older than the lens change of 21 Dec, which took away the sharp glint that hid it. Every glass pass and the
      near layer now cover the glow by the share they cover of the scene, in whatever order the bubbles are drawn; the
      glass's own glow stays whole (`rendering/native/extruded_bubble_shaders.py`, `_glow_files`). No core change. Ember
      Drift changes most, then Abyss, Deep Water and Deep Red Ocean; Kelp Cathedral and Canopy Cut hardly at all. Test
      `tests/test_native_eb_glow_behind_glass.py`; evidence
      `visualizers/extruded_bubble/glow_behind_glass/20261222_fix/`, the cause in
      `visualizers/extruded_bubble/reactivity_rebaseline/20261222_pixels_cause/`.
