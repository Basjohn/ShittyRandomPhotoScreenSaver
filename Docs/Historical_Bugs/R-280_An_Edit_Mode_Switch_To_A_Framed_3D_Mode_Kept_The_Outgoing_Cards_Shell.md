# R-280 | An Edit mode switch to a framed 3D mode kept the outgoing card's shell

**Status:** fixed 7 Dec 2026 (this entry's commit). Owner:
`QuickDisplayVisualizerOwner._resolve_current_presentation`
(`widgets/spotify_visualizer/quick_display_visualizer_owner.py`). Regression bar:
`tests/test_visualizer_display_move_retarget.py::test_an_edit_mode_switch_to_a_framed_3d_profile_publishes_with_the_targets_shell`
(after an arrow move, and on the same display). On the pre-fix owner both cases stay in `waiting_target`, and every
snapshot of the target is refused.

## Symptom

The operator's 7 Dec run went in three steps. First, the hover arrow moved the small card from display 1 to display 0,
which opens Edit. Next, the operator chose Extruded Spectrum from the context menu while Edit was still open. The card
went dead: no frame, and screen 0's visualizer drew nothing (`viz_revision_hz=0.00`). After 12 s the activation
deadline failed (`[MODE_ACTIVATION_FAIL] reason=deadline:waiting_target`), and the CUSTOM reload rebuilt the runtime
from the committed layout. That rebuild put the card back on display 1, because Edit was never saved. There,
Extruded Spectrum and then Sphere switched normally.

## Cause

Inside Edit, the owner's presentation reuses the scene's live working record. That record is Edit's stage, so a live
frame is never republished at the committed size. The reuse checked the mode, the viewport extent and the content
rotation. It did not check the shell. A switch from a planar card to a framed 3D mode changes the shell policy: CARD
and CARD_INTERIOR become FRAMELESS and VIEWPORT_RECT. Edit's hidden profile switch (`activate_edit_visualizer_profile`)
makes a draft for the new profile. On a display with no saved pose for that profile, the draft starts at the canonical
baseline, which is the planar card's own extent. So the reuse matched, and the target was resolved with the outgoing
card's shell. The controller refuses a snapshot whose shell or clip policy is not its mode's
(`publish_render_snapshot`), so every snapshot was refused. The activation waited for a published frame until its
deadline.

The worker side was healthy throughout: it delivered the target's frames at 90 Hz from the commit on. The move took no
part in the failure, except that it put the card on display 0, which had no saved Extruded Spectrum pose. On display 1,
the saved pose has its own extent, so the reuse did not match and the switch worked. The old full-opacity arrow hop
fails the same way, and so does a switch with no move on a display without a saved pose.

## Fix

The working record is reused only while its shell policy, clip policy and viewport resize capability are the mode's
own. Otherwise the owner resolves a fresh record with the mode's policy, as when the extents differ. The scene then
projects Edit's working rect onto it. The test checks where the record lands: on the new profile's draft rect, with the
frameless shell.

## Side defect fixed with it

`tests/test_visualizer_edit_footprint.py` waited for a 700 ms QML reveal with a fixed 750 ms wall-clock wait. On a
loaded machine (the chunked suite running beside another run) it lost the race. It now waits for the reveal itself,
bounded at 5 s.
