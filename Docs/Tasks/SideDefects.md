# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse and the onboarding media mismatch. The watches with
no work owed (a Studio tooltip failure, a rehearsal probe failure, an Extruded Bubble P repeat frame, an 18 Dec stall
pair) are in the [Watchlist](Watchlist.md).

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] **Waveform's floor has a faint upright seam at the middle of the frame** (21 Dec, blind audit of the older presets
      at 1600x900: a step of 1.4 to 2 grey levels at x=800, y 580 to 780; much weaker in the presets as they are,
      clearer with cloth and the key light). Find its source before any older preset takes the cloth.
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **Onboarding media disagree with their generator (20 Dec, box 4 batch 4).** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
