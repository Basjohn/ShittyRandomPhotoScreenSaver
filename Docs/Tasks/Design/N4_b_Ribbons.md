# N4.b · Ribbon and strip reuse

## Summary

The checklist for reusing Waveform's native ribbon and strip geometry for smoke, shadow and floor consumers. It traces
the ribbon history and frame geometry into the native route, exercises it in the harness, and compares packet bytes and
timings, with no second history or reconstructed strip. It also carries the Bias Cut proof-preset composition.

## Index

- [Scope and status](#scope-and-status)
- [Bias Cut](#bias-cut)

## Scope and status

[Bias Cut concept](Mockups.md#bias-cut) · [Smoke Signals](Mockups.md#smoke-signals)

**Waveform already draws native ribbons.** Use [shared proof](README.md#shared-proof-for-primitive-sheets)
when exposing the strip to Smoke Signals, Shadow Theatre or Rain-Slick Floor.

- [ ] Trace `core/ribbon_packet.py`, `core/ribbon_frames.py` and
  `rendering/quick/scene3d/waveform_plan.py::frame_geometry` into `native_route.py::waveform_program`.
  Identify bounded history, continuous-index centripetal placement, tangent/width and per-ribbon ranges.
  Extract only missing access to the same positions and frame data for emitters or casters.
- [ ] In `waveform_check.py`, exercise history wrap, one through multiple ribbons, repeated knots, steep turns,
  reversed travel and the camera-facing width variant. Compare centre, edges and reflected positions. Shift one
  continuous index as a control for attachment errors. Inspect near-end joins and silhouette motion.
  `waveform_check.py` holds only the `item` round now, so these scenes are new harness work.
- [ ] Compare packet bytes and pass timings. No second history, per-frame CPU readback or independently
  reconstructed strip. Verify the base picture and floor stay unchanged with new consumers disabled.

## [Bias Cut](Plates/Bias_Cut.jpg)

- [ ] Use an oblique Camera Position with Auto Orbit off. Widen Sheet Width, raise Local Twisting
  and Depth Bending, then tune Sheet Camber until the broad near face narrows almost edge-on. Separate
  ruby and champagne Gradient Nodes. Balance Rim Light and Filament Fineness against a dim reflective floor.
- [ ] Use `frame_geometry` for both views. No new strip type is needed. Disable Free Strands and follow
  the two continuous edges across the moving twist and its reflection. A reversal or pinched seam warrants
  a frame inspection before any smoke or shadow attachment work.
