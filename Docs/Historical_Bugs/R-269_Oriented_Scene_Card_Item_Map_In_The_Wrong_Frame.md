# R-269 | An oriented scene's card kept the window's item map, so turned own-vertex modes drew nothing

**Status:** fixed 29 Nov 2026 (found by Extruded Spectrum's P take at a quarter turn, `turned1`). Present since
ABI 35's oriented-scene branch. Owner: `native/core/src/mode_program.cpp` `sceneAnchor`. Regression bars:
`tests/test_native_waveform_port_core.py::test_an_oriented_scenes_item_lies_on_its_scene_target` and its control
`::test_control_the_windows_item_map_puts_an_oriented_item_off_its_scene_target` (the P card's real values). Audit:
checkpoint audit 14 (`git show 5aef6ee6d:Docs/Future_Work/Checkpoint_Audits_Nov21.md`). Evidence: the ES worktree's
`.artifacts/evidence/visualizers/extruded_spectrum/native_port/20261129_turned_diagnosis/` and `20261129_p_lean_built/`.

## Symptom

On a turned or mirrored display (a card with an oriented scene), the native Extruded Spectrum drew nothing: 0 lit
pixels at inputs 40, 120 and 200, with or without its overflow reach. Neon Lake's terrain was missing there on main
too. Unturned displays were correct.

## Cause

For an oriented scene, `sceneAnchor` turns the scene card's `window_from_target` into the oriented viewport's map but
kept the window's `item_from_window`. Every reader of the item map (`u_item_from_frag_x/y`, `fullTriangle`'s uv,
`cardQuad`, `itemClipMatrix`) then mixed two frames, so a mode that places its own vertices in item space put its
item off the scene target. Extruded Bubble and Waveform read neither map, so they were not affected.

## Fix

The scene card's `item_from_window` is now the card's own map composed after the inverse of `scene_from_window` (a
signed permutation with |det| = 1 and whole offsets, checked by the card parser, so the inverse is exact for every
quarter turn and mirror). Unturned cards take the old branch unchanged. Proof: the P lean set on the built module
(turned1's differing pixels from 126.3M to 60.9M, 668 frames past level 3 under the lower strictness; Neon's terrain
back at turned1). No ABI change: a core built before the fix loads and draws a turned own-vertex mode as nothing, so
the fix ships with the build of its merge.
