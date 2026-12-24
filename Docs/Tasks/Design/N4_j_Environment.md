# N4.j · Photo and backdrop environments

## Summary

The checklist for photo and backdrop environments. Both the Sphere and Extruded Spectrum consumers already have native
programs, so the work is to decide whether an actual image input is needed beyond Extruded Bubble's scene probe, test
image transitions and replacement, and confirm no recurring decode or upload. It also carries the Facet Atlas and Night
Skyline compositions.

## Index

- [Scope and status](#scope-and-status)
- [Backdrop studies](#backdrop-studies)

## Scope and status

[Facet Atlas and Night Skyline concepts](Mockups.md#backdrops)

**Both consumers have a native pair.** `rendering/native/extruded_spectrum_program.py` and
`sphere_program.py` share `extruded_spectrum_values.py` backdrop identity, pixels and crossfade
(`Reflection`). A transition's photograph is copied by the core, `environment_size` large
(`rendering/quick/scene3d/environment.py`).

- [ ] Before [N6.8](N6_8_Frost.md) composition, establish whether the actual image input is needed beyond
  EB's existing scene probe. If used, trace current and previous texture ownership, transforms, blending and
  replacement. Preserve wallpaper choice and the separate photo path.
- [ ] In `n53_core_check.py`, feed two asymmetric test images, transition between them, change size and
  replace one during a fade. Check orientation and endpoints. Swap slots as a control. Ensure a missing
  previous image cannot leak another generation's pixels.
- [ ] Confirm identical image identities cause no recurring decode or upload, including orbit. Compare
  transfer bytes, peak retained images and GPU times. Introduce shared code only for a demonstrated
  common operation. Reuse [shared proof](README.md#shared-proof-for-primitive-sheets) if a new effect consumes it.

## [Backdrop studies](Plates/Backdrops.jpg)

- [ ] **Facet Atlas · left.** Place a diagonal red stripe and a pale strip on opposite sides of a
  test-owned dark backdrop. Tilt the Sphere, adjust Voxel Size Variation and select Polished. Raise
  Mirror Cubes until both colours read on different faces. In `sphere_program.py` compare the same pose
  with Mirror Cubes at zero. The backdrop must stay put while the reflected stripes disappear.
- [ ] **Night Skyline · right.** Supply an asymmetric blurred city photo. Turn Extruded Spectrum to expose
  Bar Depth. Shape three separated peaks, keep Ghosting off, raise Gloss and Mirror Faces, then tune
  Reflection independently. Use `extruded_spectrum_program.py` to check each control in isolation. Preserve
  the baseline reflection with Mirror Faces off. Neither study needs another environment or a new caster.
