# Dedicated Visualizer proof presets

[Return to the live plan](../../../Current_Plan.md) · [Implementation order](README.md)

## Summary

The presets that each show one drawing capability at its best: those that are built and wait to be accepted, and those
that are deferred. A recolour of a shipped preset fails review. The last section says how a row is accepted; an accepted
row leaves this page.

## Index

- [Scope and status](#scope-and-status)
- [Built, waiting to be accepted](#built-waiting-to-be-accepted)
- [Deferred](#deferred)
- [Acceptance per row](#acceptance-per-row)

## Scope and status

Each row is a separate **new, editable preset**. The names are working titles. Where two modes share a primitive, each
gets its own treatment. Keep the existing mode recognisable while changing composition, camera or distribution, material
and lighting to make the featured behaviour easy to judge. Completed transitions have no work here.

## Built, waiting to be accepted

| Preset | Host and principal capability | What to look at |
| --- | --- | --- |
| [~] [Canopy Cut](Mockups.md#extruded-bubble-studies) | Extruded Bubble · N4.h shadows | Raking light across a sparse kelp stand. Shadows move with the leaves while the receiver stays fixed. |
| [~] [Abyssal Lanterns](Mockups.md#abyssal-lanterns) | Extruded Bubble · N4.m local lights | Deep water and isolated coloured sources. A passing source illuminates the near side of adjacent glass. |
| [~] [Shadow Theatre](Mockups.md#shadow-theatre) | Waveform Ribbon · N4.h directional shadows | Bold, sculptural folds against a pale matte receiver. Read the gap between a caster and its moving shadow. |
| [~] [Rain-Slick Floor](Mockups.md#rain-slick-floor) | Waveform Ribbon · N4.d rough receiver | Low view across discontinuous puddles. A moving reflection breaks up at rough patches without sliding. |
| [~] [Rainfall Echo](Mockups.md#rainfall-echo) | Neon Lake · N6.1 dynamic surface | Close overlapping impacts against quiet water and an asymmetric shore. Inspect reflected light across wave intersections. |
| [~] [Crescent Gap](Mockups.md#crescent-gap) | Neon Lake · N4.k shafts | An off-axis source grazes a ridge and disappears behind it. |
| [~] [Kerbside](Mockups.md#concrete-rain) | [Concrete Rain](Concrete_Rain.md), its street corner | Street-level pools, gutter flow and dense spray around a drain, from pavement height and in a turning view. |

## Deferred

**Everything here is deferred** (operator, 27 Dec: [Future
Work](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026)). No row is work until the operator takes
it up again. How each would be composed: [the studies](N4_Ports.md#deferred-studies).

| Preset | Host and capability | Isolated visual read |
| --- | --- | --- |
| [Smoke Signals](Mockups.md#smoke-signals) | Waveform Ribbon · [N6.3 advection](N6_3_Smoke.md) | Sparse sources trace rolling wisps. Move the ribbon away and watch older smoke continue independently. |
| [Veil Study](Mockups.md#veil-study) | Waveform Ribbon · fine fog | Fine bright edges crossing deep haze. Compare full and reduced layers during orbit for halos and leaks. |
| [Molten Crown](Mockups.md#melt-pool) | Melt Pool · N6.7 | A low chamber rim silhouettes thin crests and airborne droplets. Maintain continuity through a peak. |
| [Cold Sparks](Mockups.md#bubble) | Bubble · sampling | Sparse halos and thin outlines over dark water reveal coverage and radiance at fractional scale. No ice. |
| [Bias Cut](Mockups.md#bias-cut) | Waveform Ribbon · strip | A broad rose fold grazing the floor turns to gold at distance. Follow both edges and their transported normals. |
| [First Drops](Mockups.md#neon-lake-studies) | Neon Lake · population | Sparse high crowns over an exposed near shore reveal births, trajectories and retirement. |
| [Shoreline](Mockups.md#neon-lake-studies) | Neon Lake · N4.d reflection | An isolated blue summit breaks at the moving waterline. |
| [Contour Map](Mockups.md#neon-lake-studies) | Neon Lake · terrain | A winding inlet seen from above exposes mesh refinement and shoreline joins. |
| [Lightwell](Mockups.md#lightwell) | Waveform Ribbon · fog | Widely separated near and far bands move through a lit volume and its reflection. |
| [Glass Choir](Mockups.md#extruded-bubble-studies) | Extruded Bubble · optics | Offset near and far shells bend a high-contrast background without a second outline. |
| [Probe Room](Mockups.md#extruded-bubble-studies) | Extruded Bubble · N4.d receiver | A small bright source crosses a rough curved reflection during orbit. |
| [Facet Atlas](Mockups.md#backdrops) | Sphere · backdrop | Strong asymmetric backdrop highlights identify a reversed facet or sliding probe. |
| [Night Skyline](Mockups.md#backdrops) | Extruded Spectrum · backdrop | Tall sparse bars expose the differences between backdrop, faces and reflection. |
| [Blue Vault](Mockups.md#extruded-bubble-studies) | Extruded Bubble · N4.k shafts | A narrow opening lights the water at depth as bubbles cross the beam. |
| [Violet Storm](Mockups.md#violet-storm) | Neon Lake · N6.6 | One branching discharge lights the water and terrain with a distinct attack and recovery. |

## Acceptance per row

- Match the featured mock or document its shortfall. Author through the host's existing Save To Preset route. Preserve
  every existing file, selection and Custom state. Give each dedicated preset a unique identity.
- Judge the authored result separately. Use synthetic settings for automated controls and persistence. In the source
  harness hold the camera, seed and recorded input fixed. Capture the feature isolated and disabled, then its complete
  composition, at card and 4K. Include a deliberately broken control that the comparison catches.
- Follow [shared proof](README.md#shared-proof-for-primitive-sheets) for motion, cost, recovery and Studio round trips.
  Keep measured deltas separate from mock intent. Prune the row when it is accepted.
