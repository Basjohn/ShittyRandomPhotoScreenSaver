# Small changes before the next primitive

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The operator's small changes of 18 Dec 2026, done after the Kelp Habitat merge, the reworked presets 2–7 and the debt
the merge left. Landed: Neon Lake's Vertex Trace and sky drift following the voice, the terrain's Smooth brush, the
Waveform ribbon idling at half speed with its Studio gradient blocks moving both ways, Select Preset in the context
menu, and Ctrl+\ saving the whole screen in script runs. Left: the in-process test suite moves onto Vulkan with a review
of the tests' waste and design, then a full project build from GitHub. The boxes own the status.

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

- [ ] **4. Run the in-process suite on Vulkan, the default**: [Hygiene's box](Hygiene.md). At the same time, examine
  the tests for waste, churn, excessive length and poor logic or design, and fix what is found or record it there.
- [ ] **5. A full project build from GitHub** once box 4 has landed (operator, 18 Dec): both products, Windows
  and Linux, through `tools/github_remote_build.py` from the pushed commit, run in the background and its artifacts
  checked.
