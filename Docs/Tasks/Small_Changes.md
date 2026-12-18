# Small changes before the next primitive

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The operator's small changes of 18 Dec 2026, done after the Kelp Habitat merge, the reworked presets 2–7 and the debt
the merge left (reactivity check, core ceilings, Soft Focus cost, the Extruded Bubble program split), and before the
next primitive and its preset. Neon Lake's Vertex Trace and its cloud drift follow the music, Neon Lake's terrain gets a
Smooth brush and a brush box that folds away, the Waveform ribbon idles at half speed and its Studio gradient blocks
move both ways, presets join the context menu, and the in-process test suite moves onto Vulkan with a review of the
tests' waste and design, then a full project build from GitHub. The boxes own the status.

## Index

- [Boxes](#boxes)

## Boxes

Left from the Kelp Habitat merge, done first:

- [ ] The Debian WSL2 check at ABI 65 (the lead's call; probe the displays first): import, hidden Vulkan drawing, and
  Extruded Bubble with Kelp on Linux.
- [ ] Retire the finished worktrees with `tools/agent_handover.py --retire` (never remove one holding a junction): the
  near-specks one and `agent-a7c73588d63e6034e`; delete the merged branches `fix-cursor-shapes`,
  `worktree-agent-a7c73588d63e6034e`, `setup-pause` and `fix-near-specks`. Keep `bead-base` until these boxes land.

The operator's items:

- [ ] **1. Neon Lake Vertex Trace follows the music.** Operator: "is it responding to sound since it doesn't seem like
  it, it seems like it just moves on its own accord ... Even at the slowest its still quite fast as well, we want it to
  be able to crawl during soft and speed up during high. Best linked to vocals or mids like most reactivity is and avoid
  pinning or results stuck in the upper ranges, if results are .70-1.0 that's bad, big swings are always wanted." This
  ask is the operator's permission to change this reactivity, and only this; every other accepted reactivity stays
  closed. Measure first, on recorded music: what drives the trace's travel now (audio or time), its speed at the
  slowest setting, and how the drive is distributed (share of frames above 0.7). Then drive it from vocals or mids so it
  crawls on soft passages and speeds up on loud ones, with full-range swings and no pinning near the top.
  - [ ] Cloud and nebula drift: up to 30 % faster with the music, from the same drive.
- [ ] **1.1 A Smooth brush for Neon Lake's terrain (viability first).** It neither raises nor lowers: it rounds blocky,
  sharp-edged terrain without fighting the other brushes. If viable, add it. The brush box that pops out becomes
  minimisable: a click shrinks it to a small button, a click on the button expands it to the panel again.
- [ ] **2. The Waveform ribbon idles at half speed**, for the whole mode (every preset), and ramps gently to playback
  speed when music starts (check that the ramp exists; add it if not).
  Found (18 Dec): idle travel is Stream Speed's quiet end (`core/waveform_ribbon_dynamics.py` ~line 920: `stream`
  follows the level, `speed = low + (high - low) * stream`); there is no idle state, so silence travels at the quiet
  end. Design: an awake follower of the presence the model already gets (audible loudness while live, 0 otherwise),
  eased like the idle bead's (`waveform_ribbon_beads.WAKE, SLEEP` = .35 s / 2.2 s), scales the speed by
  `.5 + .5 * awake`; the head rate follows the speed, so the wave keeps its shape. Check before landing: the ring holds
  42.5 s of knots (256 at 6 Hz), so at half the 0.8 floor the history spans half the distance (continuation owner
  `core/ribbon_continuation.py`); the 0.8 floor exists because slower streams threw arcs past the frame's top
  (`visualizer_mode_settings.py` ~2288). Prime the idle history at the idle speed. Capture idle at the floor.
  - [ ] Spot-check the ribbon's gradient controls in the Studio. Defect (operator): a block moves right but not left.
    Reproduce it, fix it at its owner and test the behaviour.
- [ ] **3. Presets in the context menu by default, with a click guard.** This promotes the Select Preset row of
  [QoL's Context Menu pill](QoL.md) ahead of the pill; that box's rules hold (the live preset owner, the existing
  dropdown protections, no second selector). Presets are mutable and change often: no preset manifests, pinned names
  or counts, and no tests of the lists; the lists are built from the owner without churn (no rebuild per open when
  nothing changed). The context menu builder (the pill itself) may come now or stay in QoL; decide when there.
- [ ] **4. Run the in-process suite on Vulkan, the default**: [Hygiene's box](Hygiene.md). At the same time, examine
  the tests for waste, churn, excessive length and poor logic or design, and fix what is found or record it there.
- [ ] **4.1 Ctrl+\ saves the whole screen to `captures/` in script runs** (operator, 18 Dec: "I take screen shots very
      often and the snipping tool sucks"). With any SRPSS window focused (the saver, Settings, the Studio), Ctrl+\ saves
      the whole display that window is on, uncropped, beside what `\` already saves
      (`rendering/quick/diagnostic_capture.py`: the hovered widget or the visualizer's display). Script runs only, gated
      like `\` (`capture_allowed`): a frozen run installs nothing and pays nothing, no filter, no shortcut, no import.
      One key edge, no repeat; the PNG is written off the GUI thread as `\` writes it. Test the behaviour: the edge
      saves one full-display image, repeats save none, a compiled run installs nothing.
- [ ] **5. A full project build from GitHub** once boxes 1–4.1 have landed (operator, 18 Dec): both products, Windows
  and Linux, through `tools/github_remote_build.py` from the pushed commit, run in the background and its artifacts
  checked.
