# Dedicated Visualizer proof presets

[Return to the live plan](../../../Current_Plan.md) · [Implementation order](README.md)

## Summary

The list of dedicated proof presets to author as new, editable presets when each capability reaches production, split
into new and extended effects and conditional extensions that are authored only when consumed. A recolour of a shipped
preset fails review. A final section sets the acceptance rules for every row, and a row is pruned when accepted.

## Index

- [Scope and status](#scope-and-status)
- [New and extended effects](#new-and-extended-effects)
- [Conditional Visualizer extensions](#conditional-visualizer-extensions)
- [Acceptance per row](#acceptance-per-row)

## Scope and status

Each row is a separate **new, editable preset** to author when its capability reaches production.
The names are working titles. Where two modes share a primitive, each gets its own treatment.
Keep the existing mode recognisable while changing composition, camera or distribution, material and
lighting to make the featured behaviour easy to judge. A recolour of a shipped preset fails review.
Completed transitions have no work here. Reuse rows for existing services apply only if that service
is extended for an admitted Visualizer. Parked examples grant no implementation authority.

## New and extended effects

| Author at integration | Host and principal capability | What the preset must reveal |
| --- | --- | --- |
| [x] [Kelp Cathedral](Mockups.md#kelp-cathedral) | Extruded Bubble · N6.2 habitat (done 18 Dec) | Dark open corridor framed by rooted, rim-lit kelp over silhouetted stands. Orbit to separate near leaves from far stalks. |
| [~] [Canopy Cut](Mockups.md#extruded-bubble-studies) | Extruded Bubble · N4.h shadows | Raking light across a sparse kelp stand. Shadows move with the leaves while the receiver stays fixed. |
| [~] [Abyssal Lanterns](Mockups.md#abyssal-lanterns) | Extruded Bubble · N4.m local lights (preset 12, 22 Dec) | Deep water and isolated coloured sources. A passing source illuminates the near side of adjacent glass. |
| [ ] [Smoke Signals](Mockups.md#smoke-signals) | Waveform Ribbon · N6.3 advection (deferred, its first preset taken out 27 Dec) | Sparse sources trace rolling wisps. Move the ribbon away and watch older smoke continue independently. |
| [ ] [Veil Study](Mockups.md#veil-study) | Waveform Ribbon · N4.f2 reduced volume | Fine bright edges crossing deep haze. Compare full and reduced layers during orbit for halos and leaks. |
| [~] [Shadow Theatre](Mockups.md#shadow-theatre) | Waveform Ribbon · N4.h directional shadows | Bold, sculptural folds against a pale matte receiver. Read the gap between a caster and its moving shadow. |
| [~] [Rain-Slick Floor](Mockups.md#rain-slick-floor) | Waveform Ribbon · N4.d rough receiver | Low view across discontinuous puddles. A moving reflection breaks up at rough patches without sliding. |
| [~] [Rainfall Echo](Mockups.md#rainfall-echo) | Neon Lake · N6.1 dynamic surface | Close overlapping impacts against quiet water and an asymmetric shore. Inspect reflected light across wave intersections. |
| [x] [Ice Passage](Mockups.md#frost-and-ice) | Extruded Bubble only · N6.8 | Closed with the ice (27 Dec; what is deferred: [Future Work](../../../Future_Work.md)). The target was the [original target](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png). Show shell frost, fractured sheet, [dissolving lumps](N6_8_Frost.md#lumps-not-shards) in place of its shards, break-up and trailing dust together. |
| Deferred: [Molten Crown](Mockups.md#melt-pool) | Melt Pool · N6.7 | A low chamber rim silhouettes thin crests and airborne droplets. Maintain continuity through a peak. |
| [ ] [Kerbside](Mockups.md#concrete-rain) | Concrete Rain · N6.7 | Street-level pools, gutter flow and dense spray around a drain. Occlusion holds through a travelling camera. |

## Conditional Visualizer extensions

| Author only when consumed | Host and capability | Isolated visual read |
| --- | --- | --- |
| [ ] [Cold Sparks](Mockups.md#bubble) | Bubble · N4.a sampling | Sparse halos and thin outlines over dark water reveal coverage and radiance at fractional scale. No ice. |
| [ ] [Bias Cut](Mockups.md#bias-cut) | Waveform Ribbon · N4.b strip | A broad rose fold grazing the floor turns to gold at distance. Follow both edges and their transported normals. |
| [ ] [First Drops](Mockups.md#neon-lake-studies) | Neon Lake · N4.c population | Sparse high crowns over an exposed near shore reveal births, trajectories and retirement. |
| [ ] [Shoreline](Mockups.md#neon-lake-studies) | Neon Lake · N4.d reflection | An isolated blue summit breaks at the moving waterline. |
| [ ] [Contour Map](Mockups.md#neon-lake-studies) | Neon Lake · N4.e terrain | A winding inlet seen from above exposes mesh refinement and shoreline joins. |
| [ ] [Lightwell](Mockups.md#lightwell) | Waveform Ribbon · N4.f1 fog | Widely separated near and far bands move through a lit volume and its reflection. |
| [ ] [Glass Choir](Mockups.md#extruded-bubble-studies) | Extruded Bubble · N4.g optics | Offset near and far shells bend a high-contrast background without a second outline. |
| [ ] [Probe Room](Mockups.md#extruded-bubble-studies) | Extruded Bubble · N4.d receiver | A small bright source crosses a rough curved reflection during orbit. |
| [ ] [Facet Atlas](Mockups.md#backdrops) | Sphere · N4.j environment | Strong asymmetric backdrop highlights identify a reversed facet or sliding probe. |
| [ ] [Night Skyline](Mockups.md#backdrops) | Extruded Spectrum · N4.j environment | Tall sparse bars expose the differences between backdrop, faces and reflection. |
| [~] [Crescent Gap](Mockups.md#crescent-gap) (Preset 8, 22 Dec) | Neon Lake · N4.k shafts | An off-axis source grazes a ridge and disappears behind it. |
| [ ] [Blue Vault](Mockups.md#extruded-bubble-studies) | Extruded Bubble · N4.k shafts | A narrow opening lights the water at depth as bubbles cross the beam. |
| [ ] [Violet Storm](Mockups.md#violet-storm) | Neon Lake · N6.6, parked | If admitted, one branching discharge lights the water and terrain with a distinct attack and recovery. |

## Acceptance per row

- [ ] Match the featured mock or document its shortfall. Author through the host's existing Save To Preset
  route. Preserve every existing file, selection and Custom state. Give each dedicated preset a unique identity.
- [ ] Judge the authored result separately. Use synthetic settings for automated controls and persistence.
  In the source harness hold the camera, seed and recorded input fixed. Capture the feature isolated and
  disabled, then its complete composition, at card and 4K. For a required backend compare a diagnostic
  baseline or detail tier. Include a deliberately broken control that the comparison catches.
- [ ] Follow [shared proof](README.md#shared-proof-for-primitive-sheets) for motion, cost, recovery and
  Studio round trips. Keep measured deltas separate from mock intent. Prune this row when accepted.
