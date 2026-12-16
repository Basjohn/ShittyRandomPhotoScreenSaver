# Verify live display moves and Neon Lake editing

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for live display moves and Neon Lake editing. Display moves retarget the live Visualizer rather
than tearing it down, with one preparation-bound item left. The main body is the Neon Lake round 3 in a fixed order:
a Vertex Trace reaction, then the
sky (once a frame, moving and richer), each with its own proof and lead review. Last, a direct Sun/Moon drag in the
Studio preview.

## Index

- [1C. Operator's diagnostic run (11 Nov, evening; ahead of everything in 1B that is
  not…](#1c-operators-diagnostic-run-11-nov-evening-ahead-of-everything-in-1b-that-is-not-already-in-flight)
  - [1C.2 Display moves retarget the live Visualizer (R-194)](#1c2-display-moves-retarget-the-live-visualizer-r-194)
  - [1C.10 Neon Lake round 3 (operator, 11 Nov evening; in this
    order)](#1c10-neon-lake-round-3-operator-11-nov-evening-in-this-order)
  - [Growth hardly stands on some loud songs (side defect, 16 Dec; the operator's
    call)](#growth-hardly-stands-on-some-loud-songs-side-defect-16-dec-the-operators-call)
  - [The sky once a frame, moving and richer (operator, 16
    Dec)](#the-sky-once-a-frame-moving-and-richer-operator-16-dec)
  - [Drag the Sun/Moon in the Studio preview (operator, 6 Nov)](#drag-the-sunmoon-in-the-studio-preview-operator-6-nov)

## 1C. Operator's diagnostic run (11 Nov, evening; ahead of everything in 1B that is not already in flight)

**Context**

- Each item below starts with a root-cause box: the cause is established on the real product path (an off-screen
  reproduction or a Display 1 run), with a negative control, before anything is changed.

### 1C.2 Display moves retarget the live Visualizer (R-194)

**Context**

- Operator: "we do not want teardowns and rebuilds unless absolutely needed. They are a last resort." A display move
  attaches the session to both scenes and commits in place (decision: plan 01 M3c; rule:
  `Docs/Guardrails/Presentation_Change_Preflight.md`, "Retarget before rebuild").
- Teardown remains only for a display arrangement change, a display added or removed, the owning display lost, Settings,
  and corrupted-object recovery.

- [ ] The 1.5 s preparation bound on a cold shader cache (34 units land at 1.22-1.28 s warm, close to the bound).

### 1C.10 Neon Lake round 3 (operator, 11 Nov evening; in this order)

**Context**

- One mode (`shockwave_grid`), its own reviewed checkpoint (Islands dropped by the operator, 16 Dec).
- Every new control is a canonical spec entry in `core/settings/visualizer_mode_settings.py`, off or neutral by default,
  authored neutral into every Neon Lake preset by the repair fill, shown in Settings and the Studio through the spec,
  identical pixels and zero cost when off (a skipped branch, not a multiply by zero), Settings/Studio and engine-worker
  parity rerun, `Docs/Reference/Neon_Lake_Basin.md` and the Visualizer Reference updated.
- Everything ramps and fades; nothing pins at its ceiling on loud music and nothing mutes mid-song kicks in continuous
  play (judge on whole songs with `tools/visualizer_replay/neon_lake_music_response.py --continuous`).

#### Vertex trace

**Context**

- Operator: "would a vertex trace reaction also be viable? When on and a colour is chosen vertexes react to music
  by changing colour to the chosen colour and you could select 'Random', 'Left to Right', 'Back To Front',
  'Front To Back' and 'Center Out' as their starting points. Their speed and colour deepness effected by
  intensity, making sure not to pin."
- Viable and cheap: the land's vertex points are already drawn by a vertex shader that knows each point's
  position, and the mode already carries a small ring of travelling wave fronts from the tick to the shader.

- [ ] Design note first (half a page in `Neon_Lake_Basin.md`, seen by the lead before code): each vertex gets an
  order key in 0..1 from its position by the chosen start: Left To Right (basin x), Back To Front and Front To
  Back (depth from the saved camera's forward axis, so it reads the same from the default view), Center Out
  (distance from the lake's centre), Random (a stable hash of the cell, so it never shimmers frame to frame). A
  trace is a front that travels along the key; a vertex's colour moves toward the chosen colour as the front
  passes and relaxes back behind it over a set tail length.
- [ ] Fronts are launched by the music in the tick (a hit above the passage's own level launches one), kept in
  a small fixed ring (as the wave ring is), advanced on the logical tick, sent as one uniform array; the vertex
  shader does a few operations per vertex per live front and nothing when the ring is empty.
- [ ] Intensity drives two things, both through soft knees so neither pins: the front's speed (faster on
  louder passages, bounded so a front is always seen to travel) and the colour's depth (how far a vertex moves
  toward the chosen colour; never fully replacing the land's own colour unless the control asks for it).
- [ ] Spec controls in the Reaction workspace: "Vertex Trace" (amount, 0 = off), "Trace Colour" (editable),
  "Trace Start" (Random, Left To Right, Back To Front, Front To Back, Center Out; Title Case as written here),
  "Trace Length" (the tail). Whether land vertices only or the water's vertices too: the agent renders both
  and the lead picks.
- [ ] It composes with Growth, Indents and Spire Glow without double-brightening (the trace recolours the
  vertex; glow adds emission; together they stay under the bloom ceiling on `heavy1`).
- [ ] Evidence: one WebP of two Trace Starts on Preset 1 with a test colour from its dominant accents, one
  continuous-play run over three songs (launch counts per third, no starvation after loud passages), cost per
  frame against the overhead baseline; lead pixel review.

### Growth hardly stands on some loud songs (side defect, 16 Dec; the operator's call)

- [ ] Over the nine whole recordings the Growth drive's median is 0.04 (1985_loud1), 0.08 (human_heavy1), 0.14
  (cindarellaman_heavy2), 0.20 to 0.27 (nightsolong, growingpains), 0.43 (ragdoll) and 0.57 to 0.72 (anything_mixed2,
  samesea, dontyouseemetrying), so on the first three almost no spire stands and Spire Glow has little to light. The
  hits themselves are even (median 0.27 to 0.47 on all nine). The drive reads the passage's intensity through
  `FORMS_PASSAGE` (0.10 to 0.90). This is accepted reactivity: nothing changes unless the operator asks.

### The sky once a frame, moving and richer (operator, 16 Dec)

**Context**

- Operator, 16 Dec: Neon Lake "is already surprisingly expensive at times"; the sky saving goes "right after Vertex
  Trace. Though visual uplift is always welcome in all modes and the sky could use it ... It's better than it used to be
  but a bit lacking, I also never see the nebulas drift or move despite being sure that was worked out long ago."

- [ ] The saving: [Performance 8.3](Performance.md#83-neon-lake), round 2 (the reflected sky worked out once a frame by
  the core into a map the glass, the water and the sky pass read).
- [ ] The nebula's drift: the record already sends its turn (`uNebulaTurn`, `uCloudDrift`). Find why it is never seen
  (the speed, the presets, or a term nothing moves), with frames a minute apart on each preset, then make it read as a
  slow drift.
- [ ] The uplift, spent from what the map saves: a still sheet of today's sky on each preset first, then depth and finer
  structure in the nebula and the horizon, with the frame's cost no higher than before the saving.

### Drag the Sun/Moon in the Studio preview (operator, 6 Nov)

- [ ] The Sun/Moon is placed with Position X/Y/Z only (the retired Settings terrain section's 3/4 view had a drag).
  Give the Studio preview a direct drag for it: the same pick through the production camera as the terrain brush, one
  undoable commit on release.
