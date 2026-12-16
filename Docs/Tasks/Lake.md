# Verify live display moves and Neon Lake editing

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for live display moves and Neon Lake editing. Display moves retarget the live Visualizer rather
than tearing it down, with one preparation-bound item left. The main body is the Neon Lake round 3 in a fixed order: two
repairs first, then Spire Glow on hits, a Vertex Trace reaction, and optional Islands that rise only on exceptional
music. Each feature has its own proof and lead review. Last, a direct Sun/Moon drag in the Studio preview.

## Index

- [1C. Operator's diagnostic run (11 Nov, evening; ahead of everything in 1B that is
  not…](#1c-operators-diagnostic-run-11-nov-evening-ahead-of-everything-in-1b-that-is-not-already-in-flight)
  - [1C.2 Display moves retarget the live Visualizer (R-194)](#1c2-display-moves-retarget-the-live-visualizer-r-194)
  - [1C.8 Neon Lake: the water's edge and face lines can be hidden
    completely](#1c8-neon-lake-the-waters-edge-and-face-lines-can-be-hidden-completely)
  - [1C.10 Neon Lake round 3 (operator, 11 Nov evening; in this
    order)](#1c10-neon-lake-round-3-operator-11-nov-evening-in-this-order)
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

### 1C.8 Neon Lake: the water's edge and face lines can be hidden completely

**Context**

- Contract and evidence: `Docs/Reference/Neon_Lake_Basin.md` "Water Lines".

- [ ] Re-render the showcase WebP at Water Lines 0 with `tools/release_media.py` (Preset 3 at 0 on the heavy
  recording) and review it.

### 1C.10 Neon Lake round 3 (operator, 11 Nov evening; in this order)

**Context**

- One agent, one mode (`shockwave_grid`), four features and two repairs, each its own reviewed checkpoint.
- Every new control is a canonical spec entry in `core/settings/visualizer_mode_settings.py`, off or neutral by default,
  authored neutral into every Neon Lake preset by the repair fill, shown in Settings and the Studio through the spec,
  identical pixels and zero cost when off (a skipped branch, not a multiply by zero), Settings/Studio and engine-worker
  parity rerun, `Docs/Reference/Neon_Lake_Basin.md` and the Visualizer Reference updated.
- Everything ramps and fades; nothing pins at its ceiling on loud music and nothing mutes mid-song kicks in continuous
  play (judge on whole songs with `tools/visualizer_replay/neon_lake_music_response.py --continuous`).

#### a. Repairs first (they change what the rest is measured against)

- [ ] 1B.5's dormancy fault: an ungrown grid with React To Music off pays for the terrain-overlay path; skip it
  (identical pixels, the pre-1B.5 cost), re-measured alternated in one session; the five unattributed GL calls.
- [ ] 1B.6's paused Studio preview: a paused seek shows the reaction the fixture has at that time.

#### b. Water lines can be hidden: only 1C.8's box remains.

#### c. Spire glow on hits

**Context**

- Operator: "spires should glow an editible colour on hits. Completely optional in the Studio. If you want a test colour
  just pick one of the dominant colours."

- [ ] The hit part of the Growth drive exposed on its own (today it is mixed into the drive): a frame-field
  value and one uniform, memoryless on the fixed scale like the other drives; nothing per frame when off.
- [ ] Growth's share of a vertex's height passed to the fragment shader; emission added into the bloom target
  in proportion to that share and the hit value, so only what grew glows, tallest most; mounds glow less than
  spires by the same rule (Growth Shape decides), no separate switch.
- [ ] Two spec controls in the Studio's Reaction workspace beside Growth: "Spire Glow" (amount, 0 = off and
  identical to today) and "Spire Glow Colour" (an editable colour). No test colour is shipped in presets: the
  presets are authored at 0; for evidence use each preset's dominant accent (Preset 1 its magenta ridge colour,
  Preset 3 its gold).
- [ ] The glow rises with the hit and decays over a few hundred milliseconds (a ramp, never a flash that
  strobes); on sustained loud passages it settles below its ceiling so the next hit still reads.
- [ ] Evidence: a staged sheet (hit value 0, 0.5, 1 on Preset 1) and one driven WebP on `heavy1`; lead pixel review.

#### d. Vertex trace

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

#### e. Islands

**Context**

- Operator: "land can grow out of water but only in exceptional music circumstances"; optional, last because it touches
  the water's edge

- [ ] The standing rule changes for this one feature only, and the docs say so: the authored shoreline never
  moves; islands are extra land that may rise inside the lake while the feature is on.
- [ ] "Exceptional" defined on the music's own scale and proved on whole songs: an island rises only when the
  passage level has stayed in the top few percent of the session's own recent loudness for some seconds *and*
  a strong hit lands; a cooldown follows; a quiet or even song raises none. Calibrate by presence on the
  recorded songs (0 on `quiet_intro` until its loud end; 1 to 3 across `heavy1`), never by absolute levels.
- [ ] A few fixed island sites per preset (seeded from the terrain record, in open water away from the shore and
  the celestial reflection path), each a smooth mound; an island rises over seconds and sinks over seconds
  (fade, never vanish), and never breaches the camera floor's clearance.
- [ ] The island gets a real water's edge without recomputing the precomputed bank distance: its shoreline
  distance is analytic (distance to the island's current waterline circle), and the shore glow, wet fringe,
  wave taper and reflections read the smaller of the bank distance and the island distance. With no island up
  the term is skipped and the frame is identical to today.
- [ ] The camera floor's ripple allowance and the water reaction account for an island that is up; Growth,
  Indents, Spire Glow and Vertex Trace treat island land as land.
- [ ] One spec control, "Islands" (off by default), with at most one more for how rare; in the Studio the
  Peak fixture can force one for authoring.
- [ ] Evidence: a rise and sink WebP on Preset 1 with 4x crops of the island's waterline (glow and fringe wrap
  it, no hard ring), the whole-song launch table, GPU cost with an island up and with none, alternated in one
  session; lead pixel review. If the analytic edge cannot be made to look right, stop and report with the
  renders rather than shipping rocks without a shoreline.

### Drag the Sun/Moon in the Studio preview (operator, 6 Nov)

- [ ] The Sun/Moon is placed with Position X/Y/Z only (the retired Settings terrain section's 3/4 view had a drag).
  Give the Studio preview a direct drag for it: the same pick through the production camera as the terrain brush, one
  undoable commit on release.
