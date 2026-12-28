# N4.d · Planar reflection, probe and wet receivers

## Summary

Planar reflection, the probe and wet receivers: Waveform's mirror, its puddles and Extruded Bubble's six-face probe are
built. What is left is the mirror's missing harness evidence and the puddles' time in a turning view. The Probe Room and
Shoreline studies are deferred; their notes stand at the end.

## Index

- [Scope and status](#scope-and-status)
- [Rain-Slick Floor](#rain-slick-floor)
- [Deferred views](#deferred-views)

## Scope and status

[Rain-Slick Floor concept](Mockups.md#rain-slick-floor) · [Probe Room](Mockups.md#extruded-bubble-studies) ·
[Shoreline](Mockups.md#neon-lake-studies)

**Reuse** Waveform's mipped mirror in `rendering/quick/visualizer/native_route.py::waveform_program`,
`rendering/quick/scene3d/waveform_plan.py::floor_values` and EB's six-face probe in
`rendering/native/extruded_bubble_program.py` with `native/core/src/cube_prefilter.cpp`.
[Playbook E13/E14](../../Guides/Native_Port_Playbook.md#pb-e13) owns the coordinate and filter rules.

- [ ] **The mirror's missing scenes.** Sweep a coloured strip across the plane, clip the wrong half and check reversed
  winding, grazing angles, the receiver's UV from the main clip position and Y orientation. Resize across allocation
  boundaries, refuse an invalid target and ensure no stale mirror survives. `waveform_check.py` holds only the `item`
  round, so these scenes are new harness work.
- **When the probe changes,** run `eb_core_check.py --rounds probe` on Vulkan: every face and mip, seam rays, swapped
  faces and a deliberately wrong roughness chain. Keep cone prefiltering for cubes.
- **Neon Lake keeps its analytic basin reflection.** The struck water ([N6.1](N6_1_Surface.md)) and the ice share only
  the optical terms they really have in common with a wet floor.

## Rain-Slick Floor

Built as a candidate `[~]` (22 Dec): `rendering/gl_programs/wet_ground.py`, `puddle_values` in `waveform_plan.py`,
**Preset 12 Rain Slick** (lime and violet ribbons, Soft Mirror, Puddles 52 %). Stills in
`.artifacts/evidence/visualizers/waveform_ribbon/rain_slick/`.

- **The shared piece** (`wet_ground`, no mode's name in it, operator: "check the concrete rain mock as well first so we
  cover all bases") owns no ground and no flat plane. It is given a point's height, its water level, the ground's
  normal, colour and roughness and a ripple slope, and answers from the depth of water alone: colour (paint and grain
  darken under water, never vanish), roughness and normal (the grain's through a thin film, flat water's in a pool).
  Depth runs on from dry through damp and film to pool, so nothing is a cut-out mask. Each mode gives its height; more
  water widens the same pools and never moves them. Ripples are a slope it is given, never its own. Reflections bend by
  the final normal; streaks are long on film and stay whole in pools.
- **Music** moves the ripples alone (a steady level and a beat's burst, each its own control). Controls: Puddles (0 is
  the old picture), Puddle Size, Shore Roughness, Ripples (one quiet-to-beat range).
- **Ceiling:** .4 ms at 4K over the same scene with Soft Mirror and a still camera, .7 ms turning.
- **Cost** ([at 4K](../../Reference/Benchmarks.md#what-each-visualizer-costs), camera still, 27 Dec, card held): 3.83 ms
  for the whole picture, 1.4 of them the stones. The field costs nothing that shows; the dry ground's stones cost .25
  ms, and [kept while the camera holds](../Performance.md#8w-waveform-reference) they moved a pixel, so they are worked
  out each frame. 
- **What the pictures taught:**
  - Grey dry ground beside black water reads as camouflage. Dry ground stays dark and shows itself by glints.
  - One bright line round every pool reads as a map. The shore catches light only where the grain faces it.
  - A crisp mirror with ripples breaks into islands; a little softness turns the same ripples into light on water.
  - Texture slopes cannot make stones (no outline, depth or wet face; operator: "extremely far"). They stay as the quiet
    far ground; near ground is [real stones](N6_7_Mesh.md#stones-its-first-use).
  - What carries the plate: water that keeps a ribbon's bright edges and lets the cloth between them sink; silk ribbons
    without a diagonal net; pools 4 wide at 52 % water; stones of very uneven size on a shallow shore; a lower peak
    light, so crossings keep both colours.
  - **Light on the water** (operator: "I'd say its not a loss change if our reflections are still up to scratch"):
    large, bright, colourful, soft edged, no speckle. A pixel gathers what lies between its neighbours' reflections by
    more places read (`mirrorDrawn`), not from a blurred picture, which holds a rim's light as little more than white. A
    steep dimming curve cut soft lights out with a hard edge. Far off, the lean averaged the waves into a grey sheet, so
    a light is drawn out by so much at most (`WATER_DRAWN`): judge far water by the spread of its brightness, never by
    its mean.
- Left in the picture: [Waveform's list](../Waveform.md#floor-coverage-collision-reflection-and-viewport-changes).

- [ ] **Time a turning view** at 4K against its ceiling above, with the mirror's share by itself.
- What acceptance looks at: moving ribbons change their reflections while the puddles stay fixed through pan and music;
  with only the puddles off the dry edges are where they were. No sliding highlights, no black mirror patches, no dry
  texture lost.

## Deferred views

Deferred with the other studies (operator, 27 Dec: [Future
Work](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026)); no work now.

- **[Probe Room, lower left](Plates/EB_Studies.jpg).** Use Deep Light, dark Depth Colour, a warm
  Light Colour, sparse Large Bubbles and close Focus. Raise Lit Glass while restraining Sparkle. Follow
  one warm source through EB's existing probe and prefilter. Remove it and inspect the curved highlight
  across mips. Change the probe only if a stale face or incorrect roughness is demonstrated.
- **[Shoreline, middle](Plates/Lake_Studies.jpg).** Sculpt a single offset blue summit with Contour
  Lines against a dark sky. Use Water Reflection and gentle Wave Height. Check the existing analytic path
  in `rendering/native/shockwave_grid_shaders.py` before feeding in N6.1 normals. Zero Water Reflection,
  then restore it. The distorted inverted summit must disappear and return without moving the bank.
