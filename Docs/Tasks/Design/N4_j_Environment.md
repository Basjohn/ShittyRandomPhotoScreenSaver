# N4.j · Photo and backdrop environments

**Both consumers have a native pair.** `rendering/native/extruded_spectrum_program.py` and
`sphere_program.py` share `extruded_spectrum_values.py` backdrop identity and pixels. The reference in
`rendering/quick/scene3d/environment.py` distinguishes PhotoEnvironment from BackdropEnvironment.

- [ ] Before [N6.8](N6_8_Frost.md) composition, establish whether the actual image input is needed beyond
  EB's existing scene probe. If used, trace current and previous texture ownership, transforms, blending and
  replacement. Preserve wallpaper choice and the separate photo path.
- [ ] In `n53_core_check.py`, feed two asymmetric test images, transition between them, change size and
  replace one during a fade. Check orientation and endpoints. Swap slots as a control. Ensure a missing
  previous image cannot leak another generation's pixels.
- [ ] Confirm identical image identities cause no recurring decode or upload, including orbit. Compare
  transfer bytes, peak retained images and GPU times. Introduce shared code only for a demonstrated
  common operation. Reuse [shared proof](README.md#shared-proof-for-primitive-sheets) if a new effect consumes it.
