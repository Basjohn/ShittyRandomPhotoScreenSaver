# Resolve Studio controls and mode configuration

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

### Item 9. After the native core: QoL, then new visualizers

**Context**

- Existing-mode ports still obey every cross-backend parity/readiness rule.
- New post-flip Vulkan-only modes use the N6.7 Vulkan capability and shader-admission rule instead of a manufactured
  OpenGL twin.
- Operator, 27 Nov: from the next completely new mode on, no OpenGL version is made; on an OpenGL run (chosen or
  fallback) the mode is skipped in rotation and greyed in Settings and the Studio with its reason.
- The next mode (Reactive Liquid / Audio Melt Pool) is expected to generate its geometry, and texture effects where
  needed, with mesh shaders (N6.7).
- Still some way off.
- Expanded Visualizer continues meanwhile (item 3; plan 01, whose section 0 holds the phase ladder and the 4K budgets).

**Open work**

- [ ] Oscilloscope legibility (operator, 21 Nov; after the flip, with the other mode tweaks): a setting that slows
  the trace's apparent noise while it stays reactive and busy. Today every preset moves so fast the trace reads as
  static to the eye. Research first: which motion carries the speed (sample window, refresh of the trace, jitter
  from noise), and how to slow what the eye sees without lagging the reaction. For example, temporal smoothing of the
  displayed trace shape against the reaction envelope, or persistence. Judge it with the music-response traces and
  live rendered motion, never twitch.
- [ ] Side defect (the translator's audit, 12 Dec, pre-existing): the Studio drops an unavailable control where
  Settings shows it disabled with its reason, which breaks "fade, never vanish". Today these are Extruded
  Spectrum's three cast-shadow controls (`EXTRUDED_CAST_SHADOW_AVAILABLE = False`); `spec_properties`
  (`ui/studio/schema.py`) applies the same rule to every mode. Fix: `StudioProperty` gains an enabled state with its
  tooltip reason, the row renders dimmed, and `tests/test_studio_spec_translator.py` asserts presence and disabled,
  not absence.
- [ ] Studio camera saving has two buttons (operator, 28 Nov, later work): "I think there is duplication in save
  camera. The save camera button works well but there is a second button that claims to be involved with saving a
  camera (And tick mark glyph I think?) which is either useless or poorly explained." The second is the toolbar's
  tick, `keepViewButton` ("Keep View", `StudioShell.qml` near line 3046, `controller.keep_view`). It commits the
  previewed lens (FOV) as an undoable edit, and the orbit only when the store's camera policy allows; dolly and pan
  stay previews. Save Camera (`saveCameraButton`, `controller.saveCamera`) writes the preset's starting camera.
  Decide one model: either fold Keep View into Save Camera, or give it a name and tooltip that say what it keeps and
  how that differs. Then check every orbiting mode's round trip (`test_framed_camera_home_round_trip.py`).
