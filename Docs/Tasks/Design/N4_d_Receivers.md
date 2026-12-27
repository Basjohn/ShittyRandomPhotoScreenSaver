# N4.d · Planar reflection, probe and wet receivers

## Summary

The checklist for planar reflection, the probe and wet receivers. It reuses Waveform's mipped mirror and Extruded
Bubble's six-face probe, closes missing evidence first, then adds an optional floor-space wet mask. It also carries the
Rain-Slick Floor, Probe Room and Shoreline proof-preset compositions.

## Index

- [Scope and status](#scope-and-status)
- [Rain-Slick Floor](#rain-slick-floor)
- [Views to reproduce](#views-to-reproduce)

## Scope and status

[Rain-Slick Floor concept](Mockups.md#rain-slick-floor) · [Probe Room](Mockups.md#extruded-bubble-studies) ·
[Shoreline](Mockups.md#neon-lake-studies)

**Reuse** Waveform's mipped mirror in `rendering/quick/visualizer/native_route.py::waveform_program`,
`rendering/quick/scene3d/waveform_plan.py::floor_values` and EB's six-face probe in
`rendering/native/extruded_bubble_program.py` with `native/core/src/cube_prefilter.cpp`.
[Playbook E13/E14](../../Guides/Native_Port_Playbook.md#pb-e13) owns the coordinate and filter rules.

- [ ] Close missing evidence first. Sweep a coloured strip across the plane, clip the wrong half and check
  reversed winding, grazing angles, receiver UV from the main clip position and Y orientation. Resize across
  allocation boundaries, refuse an invalid target and ensure no stale mirror survives.
  `waveform_check.py` holds only the `item` round now, so these scenes are new harness work.
- [ ] For probe changes, run `eb_core_check.py --rounds probe` on both backends. Read every face and mip,
  check seam rays, swapped faces and a deliberately wrong roughness chain. Keep cone prefiltering for cubes.
- [ ] Add an optional floor-space wet mask and continuous film, roughness and normal terms at the receiver.
  Separate fixed seeded geography from time-varying disturbance. Invalidate static data only on its real
  dependencies. Exercise reflection-strength and roughness extremes, dry edges and sharp pools. Share only
  relevant optical terms with N6.1 and N6.8. Neon Lake keeps its analytic basin reflection.

## Rain-Slick Floor

- [ ] **How it is built** (lead, 22 Dec, before code). It starts when N4.h closes, as Concrete Rain's first ground.
  - *Made for Concrete Rain too* (operator, 22 Dec: "check the concrete rain mock as well first so we cover all bases";
    [plate](Plates/Concrete_Rain.jpg) and its annotated study). That street is wet everywhere: a thin film with pools in
    its seams, dips and gutter, on slabs, a kerb and a cambered road, with paint under the water. So the shared piece
    owns no ground and no flat plane.
  - *The shared piece* (`wet_ground`, no mode's name in it) is given a point's height, its water level, the ground's own
    normal, colour and roughness, and a ripple slope. It answers with the depth of water there, and from that depth
    alone: the colour (paint and grain darken under water, never vanish), the roughness and the normal (the grain's own
    through a thin film, flat water's in a pool). Depth runs on from dry through damp and film to pool, so nothing is a
    cut-out mask.
  - *Where water lies.* Each mode gives its height. Waveform: broad seeded hollows with a ragged edge from the
    concrete's own grain, still. Concrete Rain: its slabs, seams, camber and gutter. More water widens the same pools
    and never moves them.
  - *Ripples* are a slope the shared piece is given, never its own: Waveform's fine shimmer, and rain's rings, which
    spread, cross and add up. The rings are N6.1's strikes (a seed, a clock, a rate and a strength), first drawn there.
  - *Reflections* bend by the final normal, so rings break a lamp's streak as the plate shows. The street's lamps and
    windows draw out into long streaks on film and stay whole in pools: the depth sets how long. Wet grain near a lamp
    glitters.
  - *What each ground does in Waveform.* Water: flat, dark, sharp; it shows the ribbons' true mirror image (Soft
    Mirror's picture, little softened) and fine ripples bend it. Rim: darker concrete, a tight highlight. Dry: today's
    concrete, rough and lit by the ribbons, with next to no reflection, so a reflected arc breaks at the water's edge as
    the plate shows.
  - *Music.* Ripples alone: a steady level and a beat's burst, each its own control. Pools, edges and stones never move.
  - *Controls.* Puddles (0: off, and the picture is today's), Puddle Size, Shore Roughness, Ripples (quiet to beat, one
    range like every other such pair).
  - *Limits.* The floor's program has its mirror picture already on Vulkan; the field is worked out per pixel each
    frame, which costs nothing that shows. Ceiling: 0.4 ms at 4K over the same scene with Soft Mirror, still camera; 0.7
    ms turning. OpenGL shares the shader and draws them too, with Streaks.
  - *Judged by* the plate beside it, whole shape first, and the operator's "car lights over wet asphalt".
- [~] **Built 22 Dec, a candidate** (`rendering/gl_programs/wet_ground.py`, `puddle_values` in `waveform_plan.py`), with
  **Preset 12 Rain Slick**: lime and violet ribbons, Soft Mirror, Puddles 52%. Stills in
  `.artifacts/evidence/visualizers/waveform_ribbon/rain_slick/20261222/`. What the pictures taught:
  - Grey dry ground beside black water reads as camouflage. Dry ground stays dark and shows itself by glints.
  - One bright line round every pool reads as a map. The shore catches light only where the grain faces it.
  - A crisp Mirror with ripples breaks into islands; a little softness turns the same ripples into light on water.
  - Texture slopes cannot make stones: no outline, no depth, no wet face (operator, 22 Dec: "extremely far"). They stay
    as the quiet far ground; near ground becomes [real stones](N6_7_Mesh.md#stones-its-first-use).
  - **Four rounds of 22 Dec** (audited 5.5/7, 6.5/7.5, 6.5/8, 7/8 against the plate and on its own; stills in
    `rain_slick/20261222_silk/`, the last in `fourth/` not audited). What made the difference: water that keeps a
    ribbon's bright edges and lets the cloth between them sink, so light lies on black water; silk ribbons without the
    diagonal net; pools 4 wide at 52% water, which leaves a near bank and spits across; stones of very uneven size on a
    shallow shore; a lower peak light, so crossings keep both colours.
  - **Light on the water, 23 Dec** (the operator: "I'd say its not a loss change if our reflections are still up to
    scratch"): larger, brighter and more colourful than before, with soft edges, and no speckle. A ripple's flank throws
    neighbouring pixels up to twenty of the picture's apart, so a pixel gathers what lies between them (`mirrorDrawn`),
    by more places read, not from a blurred picture: that holds a rim's light as little more than white and lost it. The
    waves lean further, so lights lie long and soft (`WATER_LEAN`), and the curve that lets dim light sink is gentle:
    the steep one cut every soft light out with a hard edge. Far off that lean averaged the waves into an even grey
    sheet (auditor: "read as wet" before), so a light is drawn out by so much at most (`WATER_DRAWN`) and silver and
    dark lie beside each other there again: judge far water by the spread of its brightness, never by its mean alone.
  - Left: a thin broken rim of colour along the waterline, rain rings on the pools (N6.1's field), form on the near
    right bank, the lone boulder on its edge.
  - [The cost at 4K](../../Reference/Benchmarks.md#what-each-visualizer-costs), camera still (26 Dec): 5.05 ms for the
    whole picture, 2.1 of them the stones. Measured on 27 Dec, the card held at its clocks: 3.83 ms, 1.4 of them the
    stones. The field itself costs nothing that shows; the dry ground's stones beside it cost .25 ms, and [kept while
    the camera holds](../Performance.md#8w-waveform-reference) they moved a pixel, so they are worked out each frame.
    Turning is not timed.
- [ ] Implement the [demonstration controls and review](README.md#shared-proof-for-primitive-sheets) for wet/dry
  material, placement and independent sustained/transient breakup. Prove moving ribbons change their reflections while
  puddles stay fixed through pan and music. Reject sliding highlights, black mirror patches and lost dry texture.
  Compare cache rebuilds, mirror bandwidth and total cost with the dry reference.

## Views to reproduce

- [ ] **[Rain-Slick Floor](Plates/Rain_Slick_Floor.jpg).** Aim Camera Position low along two ribbons.
  Push Ribbon Separation and Depth Bending to reveal successive arcs. Use lime and violet Gradient Nodes,
  dark Surface Tint and short Streak Length. Tune Wetness and Reflectivity before adding the missing
  patch mask to `floor_values` and the floor shader. Orbit and mute only the mask to isolate fixed dry edges.
- [ ] **[Probe Room · lower left](Plates/EB_Studies.jpg).** Use Deep Light, dark Depth Colour, a warm
  Light Colour, sparse Large Bubbles and close Focus. Raise Lit Glass while restraining Sparkle. Follow
  one warm source through EB's existing probe and prefilter. Remove it and inspect the curved highlight
  across mips. Change the probe only if a stale face or incorrect roughness is demonstrated.
- [ ] **[Shoreline · middle](Plates/Lake_Studies.jpg).** Sculpt a single offset blue summit with Contour
  Lines against a dark sky. Use Water Reflection and gentle Wave Height. Check the existing analytic path
  in `rendering/native/shockwave_grid_shaders.py` before feeding in N6.1 normals. Zero Water Reflection,
  then restore it. The distorted inverted summit must disappear and return without moving the bank.
