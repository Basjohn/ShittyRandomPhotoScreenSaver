# N6.4 · Photo-textured shells and planes

**Parked.** No admitted consumer. Revisit only for a named photo-driven transition or mode under the
[primitive catalogue](../../Reference/Primitives.md). Do not build an unused path.

- [ ] At admission, specify the actual photo, crop, orientation, alpha, replacement and depth requirements.
  Compare [N4.j](N4_j_Environment.md) and existing target/mesh declarations in `rendering/native/mode.py`.
  Reuse the photo owner and generation. Avoid a second decoder or wallpaper selection.
- [ ] Prove a textured plane then the needed curved shell with a synthetic labelled image, real depth
  occlusion and perspective. Check back faces, seams, non-square images and replacement during movement.
  Swap UV axes and force a stale generation as negative controls.
- [ ] Measure peak image/mesh storage, uploads per replacement and steady frame cost. Verify static views
  do no repeat upload. Apply [shared proof](README.md#shared-proof-for-primitive-sheets) for the admitted host.
