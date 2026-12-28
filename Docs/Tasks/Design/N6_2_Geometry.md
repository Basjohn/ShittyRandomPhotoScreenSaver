# N6.2 · Static geometry and materials

## Summary

What is left of static geometry and materials: one proof of the retained mesh route, which no mode uses yet, and shared
helpers that still live in Extruded Bubble's files. The page also says what of Concrete Rain's street another mode can
take.

## Index

- [Scope and status](#scope-and-status)
- [Concrete Rain's street: what others can use](#concrete-rains-street-what-others-can-use)

## Scope and status

Extruded Bubble's [habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md) is worked out in the core's compute entries
and drawn from their buffers, so it uses none of the retained mesh route (`core/scene_geometry.py`,
`native/core/src/mesh_buffers.cpp`). That route waits for the first consumer that sends a mesh; none is scheduled.

- [ ] Rerun the static scene round with validation: `mesh_buffer_check.py --apis vulkan --rounds static_scene
  --require-validation --layer-path
  D:\SRPSS_Keep\vulkan_validation_layers` (the layer is on this machine; the stored run,
  `native_core/n3_2/20261212_n62_corner_final`, went without it). That run proves retained uploads, resize, loss/resend,
  orbit, contact shading and reversed normals/winding. Record CPU and GPU median and p90 at card size and
  4K with it: no cost is stored yet.
- That consumer takes `core/scene_geometry.py`'s conventions (Y up, counter-clockwise, unfolded receivers) and measures
  upload bytes and the time at card size and 4K before it is integrated.

## Concrete Rain's street: what others can use

The operator asked on 24 Dec whether the mode's mechanisms were adopted or left "one offing ... in some dirty corner".
Read in the code that day: the foundations it needed are the core's and every mode's, the street itself is its own.

| Mechanism | Where | Who can use it today |
|---|---|---|
| Heavy shaders compiled on threads of their own while the old picture stays; up to 16 images in a pass; a compute pass that writes its own depth into the scaled scene | native core (ABI 84 to 88) | every native mode |
| Whole-scene DLSS and FSR for a scene that is one full-screen pass, with motion vectors for what moves on it | core and [the guide](../../Guides/Upscalers_DLSS_FSR.md) | every native mode |
| How strong a hit is and how loud a voice sings, on fixed scales | `heard_music.py` | shared: Neon Lake takes it |
| Thick liquid that necks, joins and lets drops go | `liquid_body.py` ([E30](../../Reference/Primitives.md)) | written for any mode; Concrete Rain is the only one yet |
| A place marched once over many frames and kept, a view that moves without starting from the dark (`concrete_past.py`, the bands in `concrete_street.py`, the steps in `concrete_rain_program.py`) | the mode's own files | nobody: the parts are general, their names, sizes and lamps are the street's |
| Wet ground: reflected light in long columns, puddles, running waves, struck rings (`concrete_water.py`) | the mode's own files | nobody. Waveform's puddles use another text, `wet_ground.py` ([N4.d](N4_d_Receivers.md#rain-slick-floor)), which has no mode's name in it and which Concrete Rain does not use |
| Rain lit by the lamps behind it, splashes, a window with a figure behind the blind | the mode's own files | nobody |

- **Lifted when the second user comes and not before.** Each piece moves as it is, Concrete Rain drawn to the byte as
  before: the marched and kept place with the first new mode or preset that is a place, the lit rain with the first
  scene that wants weather, the wet ground with the next wet floor, which first chooses between the two there are. A
  shared text without a second user would be shaped by guessing.
- [ ] **Shared helpers that still live in Extruded Bubble's files** (`_ByIdentity`, `_ReadMemo`, `member_name`,
  `instance_name`, `upscale_method`; five modes take them from there): move them to a module of their own under
  `rendering/native/`. No picture and no pack changes.
