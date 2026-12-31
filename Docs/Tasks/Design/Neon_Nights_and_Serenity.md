# Neon Nights and Serenity

## Summary

Build two presets for existing modes alongside the other [priority work](../../../Current_Plan.md#parallel-start).
Start Concrete Rain Preset 3 **Neon Nights** first, then Waveform Ribbon **Serenity**. A builder subagent
can own each. An independent, critical Visual Auditor judges each result with the lead. Keep unrelated work
moving during builds, captures and review. All paths below start at the repository root.

## Index

- [Neon Nights](#neon-nights)
- [Serenity](#serenity)
- [Studio controls](#studio-controls)
- [Critical visual review](#critical-visual-review)

## Neon Nights

- [ ] Use `references/Concrete Rain Preset 3 Neon Nights Mock.png` (local, SHA-256 starts `833C34C1D6F3`).
  The older alley goal is now `references/Concrete Rain Preset 4 Mock.png` and stays separate. Keep Amber Night and Back Alley intact.
  Start the new street now, independently of the remaining all-angle work or disk cache experiment.
- [ ] Match the whole frame first. Place the camera low over a narrow industrial street, with upright walls
  and a deep vanishing point. Frame the distant blue high-rise, two small receding tail-light pairs and
  rain haze between dark wet shutters, drainpipes, kerbs and grates. Separate cold cyan lamps on the left
  from pink windows and neon tubes on the right. Preserve dark intervals between lights.
- [ ] Give the near water almost half the frame. Break long, source-aligned reflections across wet concrete
  and individual puddles. Show fine backlit rain through the depth, thin overlapping impact rings in
  perspective, scattered crowns and still patches. Let music move the water. Keep the street lighting
  steady through quiet passages, beats, pause and resume. Check the low view and moved views.
- [ ] Follow the [street design](Concrete_Rain.md#two-streets-two-plates) and [handover](Concrete_Rain_Handover.md).
  Use the existing Street choice, native geometry, shared lighting and water passes. Keep static work out of
  steady frames. Prove the look can be rebuilt in Studio and saved as **Neon Nights** in slot 3.

## Serenity

- [ ] Take this as the second visual assignment. Start when the heavy visual work slot is free, including
  while Neon Nights is under independent review. Second is the work order. Preserve Silk Bands and all
  other Waveform Ribbon presets. Use the next free preset slot at landing.
- [ ] Use `references/Waveform Ribbon Serenity Mock.png` (local, SHA-256 starts `CA382809CD79`).
  Start in the existing [Waveform Ribbon](../../Reference/Waveform_Ribbon.md) Studio. Try the light
  background, ribbon materials, Soft Mirror, Surface Brightness, Reflectivity, Wetness, Reflection Spread
  and Bloom before proposing any missing capability.
- [ ] Carry several translucent sheets from edge to edge across open pearl light. Keep a saturated cobalt
  strand legible among ice blue, white and lilac filaments. Vary crest height and phase. Keep the overlaps
  translucent and flowing. A fine luminous horizon separates the waves from a pale glossy floor. Mirror the
  actual moving curves, softer and quieter with distance. Look for lost whites, hard vertical streaks,
  clipping, crushed colour or a doubled image. Preserve the existing [motion and floor behaviour](../Waveform.md).

## Studio controls

- [ ] Inventory existing controls before authoring. Every new visual control belongs in its mode's Studio.
  Follow the [one-control rule](README.md#how-a-primitives-gains-reach-the-other-presets) and read
  [Settings architecture](../../Architecture/Settings_Architecture.md) before changing any keys.
  No preset-name branches, hidden tuning constants for artistic choices or new work for unrelated modes.
  Quality limits remain with 3D Quality. Use Vulkan and the native core for any new drawing.
- [ ] Account for **every light source**, including street lamps, window light, neon strips, vehicle lights,
  distant lights and any new ribbon or floor illumination. Expose colour and strength for each independently
  authored source. Keep its spill, haze and reflection consistent when it changes. Check each source in
  isolation and with the others. Keep the previous presets' values and appearance.
- [ ] Expose **water ripple strengths and depth** in Studio. Make the visible strength of each ripple source
  and the depth of its disturbance independently adjustable. Show how changing depth bends the reflection.
  Check quiet and peak responses, zero, intermediate and high settings. Reopen a saved preset and verify
  the same result without hard-coded test values.

## Critical visual review

- [ ] Give a fresh Visual Auditor the named goal, the best previous attempt and matched hidden captures.
  Judge the whole composition first, then compare at 3x by region. Score material, light placement, depth,
  detail, movement and resemblance separately. Identify specific misses and the next correction. Recheck
  each correction against the best complete frame. A good still alone cannot pass.
- [ ] Replay the same local recording through idle, quiet, loud, pause and resume, in the card and fullscreen.
  Include a tall pane, a thin strip and a wide view. Use offscreen capture and memory audio. Check motion
  for brightness jumps, drift and flicker without exposing the operator. Follow the
  [proof guide](../../Guides/Visualizer_Proofs.md) for matched 4K costs, frame times, memory, queue depth,
  stale frames and recovery after switches. Compare older presets and a different mode before and after.
- [ ] The lead checks the auditor's findings, evidence and Studio round trip. Keep an unaccepted candidate
  marked [~] with a concrete correction or test. Land each verified preset separately and retire its live
  boxes. Keep the local targets and evidence. Neither preset gates unrelated checkpoints.
