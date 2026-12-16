# Verify display editing, cursor and media geometry

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for the 11 Nov operator display defects and requests: Edit and exit behaviour, cursor shape
after exit, Neon Lake brush editing and land reaction, and the fullscreen Now Playing geometry contract with the Media
widget. Nothing here waits on the operator; the lead proves it with harnesses. What is open is mostly side defects,
evidence gaps and the Now Playing app-mixer volume child request.

## Index

- [1B. Operator defects and requests (11 Nov; backlog under section 1's Order, in
  this…](#1b-operator-defects-and-requests-11-nov-backlog-under-section-1s-order-in-this-internal-order)
  - [1B.1 Edit edits the display it was entered on (contract: plan 01
    M3c)](#1b1-edit-edits-the-display-it-was-entered-on-contract-plan-01-m3c)
  - [1B.2 Cursor keeps its changed shape after exit until a click (R-183; proof in
    1B.14)](#1b2-cursor-keeps-its-changed-shape-after-exit-until-a-click-r-183-proof-in-1b14)
  - [1B.5 Neon Lake: all visible land is brush-editable](#1b5-neon-lake-all-visible-land-is-brush-editable)
  - [1B.6 Neon Lake: smooth land reaction, Growth and Indents](#1b6-neon-lake-smooth-land-reaction-growth-and-indents)
  - [1B.7 Fullscreen Now Playing: one geometry contract with the Media widget (plan 01
    M3c)](#1b7-fullscreen-now-playing-one-geometry-contract-with-the-media-widget-plan-01-m3c)

## 1B. Operator defects and requests (11 Nov; backlog under section 1's Order, in this internal order)

- Order: the Edit/exit defects, the Studio work, the fullscreen overlay contract, window material and corners, presets
  last.
- Every fix reproduces its failure first; the lead judges visual items on rendered pixels and audits each branch
  against the pre-fix code before merging.
- **Nothing in this section waits on the operator** (operator, 11 Nov: checks are the lead's work; a remaining
  question without a simple test is a Watchlist item, never an open phase).
- What needs the real product on real hardware is proven by the lead's harnesses in 1B.14.

### 1B.1 Edit edits the display it was entered on (contract: plan 01 M3c)

- [ ] Side defect (unreproduced): in an ordinary global Edit, closing the Visualizer and then switching mode makes
  `activate_edit_visualizer_profile` return False (`rendering/quick/custom_layout_owner.py`, the `visible is None`
  branch), which looks like a forced runtime reload. Reproduce in a test or rule out.

### 1B.2 Cursor keeps its changed shape after exit until a click (R-183; proof in 1B.14)

- The harness reproduced the stuck shape only with Qt's pointer tracking cleared artificially: the real exit path is
  unproven. Proof in 1B.14 (R-183).

- [ ] Side defect: when a hovered QML item is destroyed or left, the saver window can keep the hand or arrow
  instead of the Halo until the Halo next re-applies it.

### 1B.5 Neon Lake: all visible land is brush-editable

- Contract: `Docs/Reference/Neon_Lake_Basin.md`.

- [ ] Distance-based mesh density was not built (the mesh does not know the eye, and a camera-dependent mesh
  would rebuild and pop): no render shows whether the smallest brush aliases on far land seen up close; render
  it once, and only then decide whether anything is owed.

### 1B.6 Neon Lake: smooth land reaction, Growth and Indents

- Contract and measurements: `Docs/Reference/Neon_Lake_Basin.md`. The lead decides when the reactivity is good enough
  (operator, 11 Nov).

- [ ] Side defect: `tools/visualizer_replay/waveform_music_response.py:63` silently skips recordings without PCM
  (heavy1, quiet_intro*, balanced*) and the report drops those songs without saying so: name them in the report.

### 1B.7 Fullscreen Now Playing: one geometry contract with the Media widget (plan 01 M3c)

- Contract: plan 01 M3c (what stays overlay-specific, with its reason); the old artwork-factor bridge is in
  `Docs/Architecture/Persisted_Input_Compatibility.md`.

- [ ] The safe-area edge guides are no longer drawn in Fullscreen Edit (as in ordinary Edit); confirm that is
  wanted or restore them through the ordinary guide owner.
- [ ] Evidence gap: no side-by-side render of the Media widget's own Edit beside Fullscreen Edit (it needs an
  off-screen harness that drives ordinary Edit on a Media card); build it beside
  `tools/expanded_visualizer_evidence.py`.
- [ ] **Now Playing app-mixer volume child (operator, 18 Nov; new request supersedes only the old "no volume rail" HUD
  design, not the OSD):** add a separate, independently editable volume child inside fullscreen Now Playing using the
  Media widget's existing volume child presentation, application-mixer volume authority, semantic colours and material
  surface. **The Volume OSD controls system volume; this new rail controls application mixer volume.** Never
  substitute one value/endpoint for the other, add a second volume owner/poller, or display a fabricated app level
  when the existing Media model cannot provide one.
  - [ ] Default placement follows Now Playing's artwork side: just **left of the artwork** when artwork is on the
    left, and just **right of the artwork** when artwork is on the right; orientation changes and Now Playing
    movement/resize move the authored default together. The rail remains its own adjustable/movable child under the
    existing Fullscreen Edit child-geometry, containment, guides, Undo, Save/Cancel and profile persistence rules;
    respect explicit child offsets rather than re-snapping them on every layout change.
  - [ ] Inherit the working Media volume child's tint, opacity/material, border and shadow semantics; verify surface
    rendering on bright/dark fullscreen Visualizers without demanding continuous Visualizer captures. Keep system OSD
    priority and separate OSD geometry unchanged. Test both alignment sides, missing app-volume capability, edit round
    trips, multiple displays/DPR and ordinary Media parity. Detail belongs to plan 01 M3c's existing Now Playing child
    contract, not a second fullscreen editor or a new native-core workstream.
