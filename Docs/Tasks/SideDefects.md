# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse, the onboarding media mismatch and Extruded
Spectrum's first mirror frame on Vulkan. The watches with
no work owed (a Studio tooltip failure, a rehearsal probe failure, an Extruded Bubble P repeat frame, an 18 Dec stall
pair) are in the [Watchlist](Watchlist.md).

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
- [ ] **Extruded Spectrum's first mirror frame on Vulkan draws another reflection (20 Dec, the suite on Vulkan).** In
      the Studio's snapshot path, the first Mirror frame after a non-mirror one differs from every later render of the
      same frame in 23,767 of 153,600 pixels, by up to 193 levels; the later renders agree exactly, and OpenGL agrees
      within one level. Likely a reflection target read before its first write after the variant changes (not traced).
      Red until fixed:
      `tests/test_extruded_spectrum_studio.py::test_the_production_renderer_fills_the_viewport_and_draws_the_production_frame_identically`.
