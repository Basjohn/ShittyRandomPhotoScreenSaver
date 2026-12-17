# R-302: Live Neon Lake drew the last preset's lake in the new land (2026-12-17)

**Status:** fixed (native core ABI 64). Guard: `tests/test_neon_land_switch.py`; the camera half in
`tests/test_framed_camera_home_round_trip.py` and `tests/test_studio_camera_survives_edits.py`.

## What was seen

"Neon Lake Camera in Studio and playback do not match ... The terrain etc is completely different in the studio (and
better) than it is in live even after I click reset camera" (operator, with two screenshots on Custom).

## Cause: the land

The land's heights reach the card by an upload job, so the new texture is drawn some records after the record that names
it. The work the core does once per land (the shoreline, `neon_shore`; Growth's sites, `neon_growth_sites`) is triggered
by a number in the record. It ran at that first record, over the texture of the land before, and was then "done" until
the land changed again. The card showed Custom's hills with Preset 5's lake, and Growth's spires where the last land's
summits had been. On the operator's own scene that was 17 % of the picture.

The Studio and every capture prepare a frame whole, with the upload inside it, so neither ever showed it, and no test
did either: a pytest process has no upload service at all ("route": "in_frame").

## Cause: the camera

Custom had no camera home of its own. Reset Camera went to the mode's factory view and also wrote the factory lens
(30 degrees) over Custom's own (40), so a reset moved the saver further from the Studio, not closer.

## Fix

- **Core:** an entry triggered by a record field also runs when an item texture sampled by any entry of that field has
  changed since it last ran. All of a field's entries rerun together, since a later one reads what an earlier one wrote.
- **Camera:** Custom's home is the camera last saved for it in Settings or the Studio, with Custom's own lens
  (`custom_slot_home`, `framed_camera.home_view(custom=)`). Flying in the saver never moves it. Canonical until one is
  saved, so a Custom made before this needs one Save Camera.

Proof: the operator's scene switched the way playback does it differs from a fresh drawing in 155,215 of 921,600 pixels
on the old core and in none on the new; the real saver stepped Preset 5, 6, Custom and flown matches a fresh drawing
(`.artifacts/evidence/visualizers/neon_lake/20261217_studio_live_mismatch/`).

## Lesson

Work keyed on a value in the record is only right if everything it reads has arrived with that record. And a capture
that prepares its frame whole cannot prove playback: a test for something playback does over several records must turn
that off and draw on a started Vulkan backend.
