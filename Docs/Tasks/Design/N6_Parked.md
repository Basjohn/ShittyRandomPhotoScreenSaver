# N6.4 to N6.6 · Parked primitives: photo shells, deformable sheet, lightning

## Summary

Three primitives with no admitted consumer: photo-textured shells and planes (N6.4), an opt-in deformable sheet (N6.5)
and procedural lightning with local light (N6.6). Nothing is built until a named mode or transition asks; no unused path
is built ahead of one. Deferred with the other primitives after the ice (operator, 27 Dec 2026).

## Index

- [N6.4 Photo-textured shells and planes](#n64-photo-textured-shells-and-planes)
- [N6.5 Opt-in deformable sheet](#n65-opt-in-deformable-sheet)
- [N6.6 Procedural lightning and local light](#n66-procedural-lightning-and-local-light)
  - [Violet Storm, an illustrative example only](#violet-storm-an-illustrative-example-only)

## N6.4 Photo-textured shells and planes

Revisit only for a named photo-driven transition or mode under the [primitive
catalogue](../../Reference/Primitives.md).

- At admission, specify the actual photo, crop, orientation, alpha, replacement and depth requirements. Compare [the
  photo environment](../../Reference/Primitives.md#e7) and existing target/mesh declarations in
  `rendering/native/mode.py`. Reuse the photo owner and generation. Avoid a second decoder or wallpaper selection.
- Prove a textured plane then the needed curved shell with a synthetic labelled image, real depth
  occlusion and perspective. Check back faces, seams, non-square images and replacement during movement.
  Swap UV axes and force a stale generation as negative controls.
- Measure peak image/mesh storage, uploads per replacement and steady frame cost. Verify static views
  do no repeat upload. Apply [shared proof](README.md#shared-proof-for-primitive-sheets) for the admitted host.

## N6.5 Opt-in deformable sheet

The existing Membrane and Page Curl do not by themselves require a simulation.

- Require a concrete deformation that the [E22 bendable grid](../../Reference/Primitives.md#e22) and [heightfield
  sampling](../../Reference/Primitives.md#e24) cannot already produce. Define the minimum surface state, constraints,
  fixed boundary points, quality bound and reset rules for that consumer.
- With `native/core/src/mesh_buffers.cpp` and the existing compute seam, test a flat sheet, one displaced
  point and pinned edge, then a large time gap. Check continuity, normal orientation and depth in motion.
  Release a pin deliberately to demonstrate detection. Do not alter existing transitions.
- Record worst-case mesh and state bytes, update/draw cost and off-state resource counts. Apply
  [shared proof](README.md#shared-proof-for-primitive-sheets) only upon admission.

## N6.6 Procedural lightning and local light

Establish the need for both bolt geometry and light before scheduling. [Violet Storm
concept](Mockups.md#violet-storm), illustrative only; no lightning path exists by virtue of it.

- Define endpoints, branch budget, stroke width, lifetime, local light falloff and intensity limits for the actual
  consumer. Reuse the native mesh path and existing bloom in `native/core/src/post_stages.cpp`. Use [reduced
  layers](N4_Ports.md#fine-fog-and-veil-study) only for soft contributions. Keep bolt edges at full resolution.
- Test a deterministic branching strike over near/far receivers. Verify endpoint attachment, depth
  occlusion, coincident light and decay without strobing. Offset the light or repeat a terminated event as
  controls. Avoid wide lines and an independent event clock.
- Measure peak branches, pass counts and GPU tails at the event cap. Ensure complete dormancy between
  effects where applicable and run [shared proof](README.md#shared-proof-for-primitive-sheets) after admission.

### [Violet Storm, an illustrative example only](Plates/Lightning.jpg)

- Only if admitted for Neon Lake, sculpt a steep right bank. Pair low Water Reflection with violet
  Vertex Colour, dark Volumetric Clouds and the Celestial Body off. Leave most of the frame to the sky.
- In that case, attach a short-lived branching stroke to a sampled ridge position in
  `rendering/native/shockwave_grid_program.py`. Share the strike event with terrain and water lighting.
  Mute the local flash while keeping the bolt to detect a missing receiver response. Restore both and
  verify a dark interval after decay. No lightning path exists by virtue of this example.
