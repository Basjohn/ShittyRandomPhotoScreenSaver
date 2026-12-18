# Small changes before the next primitive

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The operator's small changes of 18 Dec 2026, done after the Kelp Habitat merge, the reworked presets 2–7 and the debt
the merge left (reactivity check, core ceilings, Soft Focus cost, the Extruded Bubble program split), and before the
next primitive and its preset. Neon Lake's Vertex Trace, its sky drift and the terrain's Smooth brush have landed; the
Waveform ribbon idles at half speed and its Studio gradient blocks move both ways, presets join the context menu, and
the in-process test suite moves onto Vulkan with a review of the tests' waste and design, then a full project build from
GitHub. The boxes own the status.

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
  - [~] Built on `kelp-habitat` (18 Dec; `IDLE_STREAM`, `awake`; tests in `test_waveform_stream.py`). Still to do
    before landing: a hidden capture of idle at the 0.8 quiet end and the default, to check the history still fills
    the view, then the ramp into recorded music; a Sonnet audit from the diff.
    The Waveform files (31) found six failures with it (log `logs/pytest_chunked/20261218_052522_51463659`):
    `test_waveform_beads` (echoes at even distances [12], eases between two speeds, Bead While Idle fades in silence,
    nothing pops inside the view: 0.21 against 0.12), `test_waveform_height_shift` (tilt shift leads on the travel
    side) and `test_waveform_memoryless_response` (Frozen Past enters without a pop: 2.44 against 2.18 x 1.05). The
    bead rides the stream (`stream=self.speed`) and Frozen Past advects with it, so a slower or ramping idle stream
    reaches both: find whether each is a real pop or a test that assumed idle = the quiet end, fix at the owner.
  - [ ] Spot-check the ribbon's gradient controls in the Studio. Defect (operator): a block moves right but not left.
    Reproduce it, fix it at its owner and test the behaviour.
    [~] Built (18 Dec): the strip's Repeater took the node list as its model, so every drag move (and the press
    itself) rebuilt every node and the MouseArea holding the drag; the move also ignored the MouseArea's -4 px margin,
    biasing each move 4 px right. The Repeater now counts the nodes and the move places the pointer on the strip less
    its grab. `tests/test_studio_gradient_drag.py` drags both ways (the original QML fails both).
- [ ] **3. Presets in the context menu by default, with a click guard.** This promotes the Select Preset row of
  [QoL's Context Menu pill](QoL.md) ahead of the pill; that box's rules hold (the live preset owner, the existing
  dropdown protections, no second selector). Presets are mutable and change often: no preset manifests, pinned names
  or counts, and no tests of the lists; the lists are built from the owner without churn (no rebuild per open when
  nothing changed). The context menu builder (the pill itself) may come now or stay in QoL; decide when there.
  Found (18 Dec): the only preset switch is Settings' slider handler (`ui/tabs/visualizer_settings_context.py`
  `_on_visualizer_preset_changed`, `_snapshot_custom_visualizer_mode`, `_restore_custom_visualizer_mode`), bound to
  its widgets. Design: move its config work to one core owner in `core/settings/visualizer_presets.py` (snapshot
  Custom when leaving it, restore Custom when returning, else the curated preset with REPLACE semantics, its index
  and its starting view); Settings delegates to it with its live widget config, and the saver's menu calls it with
  the stored config, then saves through the settings manager (the live path applies it). The menu: a Select Preset
  submenu beside Change Visualizer for the current mode (`engine/display_manager.py` `_refresh_quick_context_menu`,
  `rendering/quick/context_menu.py` `build_quick_context_menu_entries`), names from `get_preset_names`, the active
  index checked; its action routes through `_handle_quick_context_action` like `visualizer`. Click guard: the menu's
  admitted-action path. No-churn: the names come from the owner's cached catalogue (`catalogue_token`).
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
