# Run D1 checks and close tooling gaps

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of the lead's own verification runs and tooling clean-up. It lists a long Display 1 session
(cursor after exit, expanded Visualizer, Now Playing, windows, widgets, materials, Studio), frozen-build and
audio-endpoint checks, a tooling consolidation and retirement list, and one housekeeping note about missing Extruded
Bubble evidence media.

## Index

- [1B.14 Lead verification runs (operator, 11 Nov: "why can you not make tests that
  exercise…](#1b14-lead-verification-runs-operator-11-nov-why-can-you-not-make-tests-that-exercise-these)
- [1B.16 Tooling (Docs/Reference/Tooling.md)](#1b16-tooling-docsreferencetoolingmd)
- [1B.15 Housekeeping the lead decided (engineering choices, not operator
  decisions)](#1b15-housekeeping-the-lead-decided-engineering-choices-not-operator-decisions)

### 1B.14 Lead verification runs (operator, 11 Nov: "why can you not make tests that exercise these?")

**Context**

- Tools: `--only-display <index>` (RUN only, fails closed) and `tools/d1_run.py` (the real saver on one display,
  bounded, frames read back from the saver's own window and from the desktop, crops, logs; refuses the primary display;
  `--help` holds the recipes); both in `Docs/Reference/Harness_Index.md`.
- Permissions (operator, 11 Nov): bounded runs on Display 1 are the lead's; Display 0 is rare (the lead only, through
  `--allow-primary`, never in a test, recipe or automated run; agents never take it); builds run only through GitHub's
  workflows.
- Agents build harnesses and prove them hidden; each visible run is short, bounded, fails closed and tears down.
- Every check in this plan that needs a visible native window, Display 1 or the real product is a box here; visible
  runs wait for the existing hold (section 0) to lift, and none holds a step open.

D1 session (the lead's: bounded, Display 1, recorded music, the operator's wallpapers):

- [ ] Cursor after exit (R-183) with `tools/cursor_exit_observer.py`: key, click, mouse-move, link click (browser launch
  stubbed), Settings and Dashboard exits, the pointer placed over the saver on D1 for the run and put back after; a
  verdict per path. Then R-183 is accepted, or the failing path is fixed at the retire owner and re-run.
- [ ] Held-right pan: real pointer capture on a foreground window (press, drag, release; a click still opens the menu on
  release; focus loss mid-pan releases the capture).
- [ ] Expanded Visualizer: expand, collapse, the fullscreen arrows offered for the real arrangement, the move toward D1
  from a hidden D0-side owner where that can be driven without showing anything on D0; the expanded card's inset
  (operator, 7 Nov: "Don't reach nearly close enough to the screen borders") and the ordinary widgets and their shadows
  fading out with it (operator: "Don't really hide/disable the widgets underneath"). What truly needs both displays
  visible is listed in the report, not assumed.
- [ ] Now Playing, drag and hover driven by messages: Show On Hover (`now_playing.hover_reveal`) and its parts as the
  block's children in Fullscreen Edit (`now_playing.child_geometry`): the child lock, a part drag and the hover
  re-fade.
- [ ] Settings and Studio windows: corner drag and resize from each corner by messages (the alpha-1 corner pixels keep
  input); the Studio's corners captured natively; the themed scrollbars (every Settings tab's scroll area, the theme
  and Sources lists, the Studio's QML bars; the Sources and Themes lists showed unthemed black native bars in
  off-screen renders) on a real Windows 11 hover; the theme filter's popup and autocomplete (theme them through
  `shared_styles` if they are native bars there); native popup composition (DWM shadow, material), the opaque
  no-material body, the Studio chrome cast over both wallpapers and the Revert confirmation over a running display.
- [ ] The paused saver's windows (R-279, the taskbar button): Settings and a Studio opened from the paused saver come
  over the displays and each shows a taskbar button with the SRPSS icon; the displays show none.
- [ ] Live Settings natively: the opening before the first reveal (lifetime, freeze); live Style Overrides and theme
  changes reach the Visualizer and Context Menu material in the current display generation
  (`_configure_quick_auxiliary`), the global opacity override included.
- [ ] Mode switches: on the engine worker no ghost of the outgoing mode after its fade-out (R-184: Sphere, Extruded
  Spectrum, Waveform Ribbon); inside Edit after the small card's arrow move, Extruded Spectrum (or Sphere) fades in on
  the card (R-280).
- [ ] Rotate: one mode per family (a bar mode, a ring or curve mode, a 3D mode) in ordinary and fullscreen Edit; the
  rectangle/quarter-turn glyph against Reset Camera as zoomed crops; the Studio's Rotate control per family, upright
  handle labels and the rotated brush/drag feel (the drag lands where the pointer is).
- [ ] Fullscreen overlays: Media Bar and Floating Glyphs styles, long metadata fitting, multiline Edit boxes and the
  optional album with Save/Cancel; the Reset Camera glyph's coloured edge fringes seen in off-screen crops (paint it as
  a path like the arrows if they show); R-221, Fullscreen Hide Borders with pixel shift stepping, and whether the
  operator's lavender edge colour came from the shift.
- [ ] Widgets: Achievement Pulse child placement with `--geo` after Settings/fullscreen return (replaying the saved
  payload on Edit entry must not change the canvas; disabled provider fields must not count as painted capsule rows);
  Gmail and Reddit column gestures by messages (top grips reorder; solid-span endpoints change start/width and
  truncation); the volume child's drop shadow on the frozen settings set with the volume child switched on
  (`--setting`), a 4x crop of the volume bar (R-187); the RSS Pools marks with real stored health after a real fetch.
- [ ] Materials: the supplied widget material screenshots beside current cards on both wallpapers (the good
  Glass/Frosted volume surfaces, Glass inset/distortion, Studio panels/tabs/headers/wells), the inner rim, transport,
  mute and volume, dark and light palettes and the linked material choice; Settings Opacity Adjust and Widget Opacity
  Adjust in Style Overrides (-1..1, neutral 0); live Studio material switching, snap and resize.
- [ ] Studio, driven by messages: the shared semantic material on panels, workspace tabs, section headers, tools and
  instrument wells; native snap/resize/maximise; light-theme shadows; the drag feel with `tools/studio_drag_profile.py`
  (per move on the 0.07 ms scale of `Docs/Reference/Visualizer_Studio.md` "Drags are batched"); orbit, then drag
  sliders (the view stays); close by every path (one clean change to Settings, no swap); a slider drag holds through a
  vertical wobble on every mode; the no-automatic-Custom prompt's wording and buttons over a real Studio; the terrain
  brush (strokes posted by messages).
- [ ] First reveal on the worker, one heavy mode, without load: the time from activation to the first drawn frame.

Other lead runs:

- [ ] Frozen build: `tools/github_remote_build.py` on the pushed commit (the lead's standing permission).
  - [ ] From the artifact: the engine worker's import closure is QtCore only and the image worker's Qt
    dependencies are the expected ones (the oracle of `tests/test_visualizer_engine_import_weight.py`, run
    against the frozen manifest); icons unchanged.
  - [ ] The frozen product on D1 with diagnostic flags: worker memory flat across a Settings round trip; the
    first Neon Lake activation logs a cold link or a cache hit and never an activation-failure reload; the
    second run a cache hit.
  - [ ] In the same frozen run: saves work, and a Studio opens (the 6 Nov "QtQuick.Controls.Basic is not
    installed" fix; contract `Spec.md`, frozen QML package contract;
    `test_every_shipped_qml_import_survives_the_frozen_prune`).
- [ ] Real audio endpoints: a test that opens real WASAPI loopback in the engine worker and drives the product's own
  device-change path with one default-device change to the other endpoint (the notification delivered with its real id;
  no system setting changed) and capture resuming on it; it skips cleanly with a stated reason where the machine has no
  second endpoint.
- [ ] `tools/d1_run.py` hands `screen.grabWindow(0)`, a `QPixmap`, to its writer thread (`_write_frame`; 12 Nov night
  audit, low 1). It works only because Windows' platform reports threaded pixmaps: convert with `.toImage()` on the
  GUI thread (one frame's copy) so the tool does not depend on it.

### 1B.16 Tooling (Docs/Reference/Tooling.md)

**Context**

- The medium and low Tooling.md rows stay unless a caller check proves them dead.
- Harness and tooling audit (operator asked, 6 Dec; static, nothing run): full table in
  `.artifacts/audits/tooling_audit_20261206.md`. Every delete or merge removes its Tooling.md row in the same commit
  (`tests/test_tooling_inventory.py`); `tests/test_artifact_paths_contract.py` lists several of these tools.
- [ ] Consolidate the four hidden display hosts onto `surface_material_capture.NativeHiddenScene` (built on
  `bootstrap.native_hidden_host`): `expanded_visualizer_evidence.HiddenDisplayHost` (5 test importers),
  `onboarding_preview_foundry._HiddenQuickScene` (2 smokes), `native_transition_capture`. Move the display-rect,
  share and overscan options in first. Highest value, highest risk (test importers).
- [ ] Merge the five shader bakers (`eb_`, `es_`, `neon_`, `sphere_native_shaders.py`, `waveform_shader_files.py`)
  into one `--mode X --check/--write` tool (Waveform writes files, not packs: its own branch).
- [ ] Fold the per-mode music-response scripts (Extruded Bubble, Waveform, Neon Lake) into one, and the eight
  reactivity audits behind `mode_audit.py` (tooling only; no reactivity change). Fold the EB one-question probes
  into `extruded_bubble_forensics.py`, the Bubble breathing pair into `bubble_response_comparison`, and the weather
  and SVG converters into `convert_svg_to_png.py`.
- [ ] Retire, after a caller check each: `media_key_matrix_harness.py` (broken: requires `DisplayWidget`/GL
  compositor log lines nothing emits; keep `media_key_reality_harness.py`, retire the other U-05 harnesses once U-05
  is confirmed closed), `flicker_test.py` + `winprobe_observer.py` (move `_apply_main_py_setup` into
  `tests/test_qtquick_bootstrap.py` first), `settings_borderless_capture.py` (no callers), the six real-window
  `qtquick_*_smoke.py` cards covered by `card_surface_capture`/`ordinary_widget_resize_capture`,
  `tests/_gl_test_utils.py`, `tests/_eb_drift_solver_fp64_baseline.py` (if D4 is accepted),
  `SRPSS_R80_ABC_Runner_GUI_v2.py`, `gc_gen2_attribution_harness.py`, `viz_logical_gil_contention_harness.py`,
  `native_schema_check.py`, `check_ui_parity.py`, the three `tools/labs/ribbon_*_probe.py`, the
  `settings_migration_audit.py` CLI (keep `resolvable_key_gaps`).
- [ ] Trim the dead record-mode branches of `backdrop_pyramid_check.py`, `transition_route_check.py` and
  `fullscreen_pass_check.py` (they import deleted modules); keep `transition_references.py` (the frozen oracle).

### 1B.15 Housekeeping the lead decided (engineering choices, not operator decisions)

- [ ] Extruded Bubble evidence of 20 Oct: the references now point to
  `.artifacts/evidence/visualizers/extruded_bubble/20261020/` (`RELOCATED` in `tools/artifact_migration.py`),
  but neither that folder nor the old `Docs/Reference/Extruded_Bubble/Evidence/2026-10-20/` exists on disk any
  more: the media `Investigation.md` cites is gone. Say so in `Investigation.md` (one line under its evidence
  list) so nobody hunts for it; the 22 and 23 Oct folders are still referenced and still ignored by git.
