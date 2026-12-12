# N4.b · Ribbon and strip reuse

**Waveform already draws native ribbons.** Use [shared proof](README.md#shared-proof-for-primitive-sheets)
when exposing the strip to Smoke Signals, Shadow Theatre or Rain-Slick Floor.

- [ ] Trace `core/ribbon_packet.py`, `core/ribbon_frames.py` and
  `rendering/quick/scene3d/waveform_plan.py::frame_geometry` into `native_route.py::waveform_program`.
  Identify bounded history, continuous-index centripetal placement, tangent/width and per-ribbon ranges.
  Extract only missing access to the same positions and frame data for emitters or casters.
- [ ] In `waveform_check.py`, exercise history wrap, one through multiple ribbons, repeated knots, steep turns,
  reversed travel and the camera-facing width variant. Compare centre, edges and reflected positions. Shift one
  continuous index as a control for attachment errors. Inspect near-end joins and silhouette motion.
- [ ] Compare packet bytes and pass timings. No second history, per-frame CPU readback or independently
  reconstructed strip. Verify the base picture and floor stay unchanged with new consumers disabled.
