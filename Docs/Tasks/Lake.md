# Verify live display moves and Neon Lake editing

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for live display moves and Neon Lake editing. Display moves retarget the live Visualizer rather
than tearing it down, with one preparation-bound item left. Then Neon Lake: the blocky water at its shore, and a direct
Sun/Moon drag in the Studio preview.

## Index

- [1C. Operator's diagnostic run (11 Nov, evening; ahead of everything in 1B that is
  not…](#1c-operators-diagnostic-run-11-nov-evening-ahead-of-everything-in-1b-that-is-not-already-in-flight)
  - [1C.2 Display moves retarget the live Visualizer (R-194)](#1c2-display-moves-retarget-the-live-visualizer-r-194)
  - [1C.10 Neon Lake round 3 (operator, 11 Nov evening; in this
    order)](#1c10-neon-lake-round-3-operator-11-nov-evening-in-this-order)
  - [Growth hardly stands on some loud songs (side defect, 16 Dec; the operator's
    call)](#growth-hardly-stands-on-some-loud-songs-side-defect-16-dec-the-operators-call)
  - [Blocky water at the shore (operator, 17 Dec)](#blocky-water-at-the-shore-operator-17-dec)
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

### Growth hardly stands on some loud songs (side defect, 16 Dec; the operator's call)

- [ ] Over the nine whole recordings the Growth drive's median is 0.04 (1985_loud1), 0.08 (human_heavy1), 0.14
  (cindarellaman_heavy2), 0.20 to 0.27 (nightsolong, growingpains), 0.43 (ragdoll) and 0.57 to 0.72 (anything_mixed2,
  samesea, dontyouseemetrying), so on the first three almost no spire stands and Spire Glow has little to light. The
  hits themselves are even (median 0.27 to 0.47 on all nine). The drive reads the passage's intensity through
  `FORMS_PASSAGE` (0.10 to 0.90). This is accepted reactivity: nothing changes unless the operator asks.

### Blocky water at the shore (operator, 17 Dec)

- [ ] With the shore colours on, moving water on Presets 1 and 2 shows "sharp blocks instead of water like smooth
      curves".
  - Found 17 Dec: the stored distance to the bank is measured from the painted cells, so it is blocky, and Preset 2's
    very shallow cells (under the visible shoreline's height) count as bank there while the water covers them: the glow
    starts at their square edge. Elsewhere the visible contour wobbles once per cell, and the land's foot rises at
    square cells.
  - Fix: one smooth signed distance to the visible shoreline, worked out by the native core once per land change (as
    Growth's sites are), read by the line, the glow, the rings, the waves' ease and the land's foot. Coasts move less
    than half a cell; small islands stay. Cost no higher than now.
- [ ] Then the presets a step nearer their goal pictures, only where the gap can be closed and nothing better is lost
  (operator, 17 Dec), and one showcase WebP for the Moon, the sky and the water together.

### Drag the Sun/Moon in the Studio preview (operator, 6 Nov)

- [ ] The Sun/Moon is placed with Position X/Y/Z only (the retired Settings terrain section's 3/4 view had a drag).
  Give the Studio preview a direct drag for it: the same pick through the production camera as the terrain brush, one
  undoable commit on release.
