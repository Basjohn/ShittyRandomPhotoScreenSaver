# R-NEW: A cancelled Edit left its place behind

**Seen:** never reported; found on 28 Dec while the Visualizer's place was read for a cut, shown on 1 Jan. Inside Edit
the card is moved, the mode changes to one with another layout profile (planar to a framed 3D mode, say) and perhaps
back, then Cancel. The next frame drew the card at the cancelled place. Where nothing is stored the card also stopped
following its authored place until the program started again. On another display the cancelled place could even be one
of that display.

**Cause:** a change of mode inside Edit takes the target's place from the open Edit's draft
(`VisualizerAdmission.layout_profile`), and the owner kept that answer as the stored rectangle. Save writes it anew;
Cancel restored the session's items alone.

**Cure:** `QuickCustomLayoutOwner.cancel` has the Visualizer's place (`VisualizerPlace.drop_drafted_place`) read what is
stored again once the session is over and the card is back on its display, only where that Edit changed the layout
profile.

**Guard:** `test_cancel_after_a_mode_switch_inside_edit_leaves_no_place_of_the_cancelled_one`
(`tests/test_visualizer_display_move_retarget.py`) with the real overlay, session and admission: with and without a
stored place, there and back, staying in the new mode, and after a hop to the other display. Without the call all six
cases fail.
