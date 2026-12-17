# R-303: The first camera key on Neon Lake turned the engine worker off (2026-12-17)

**Status:** fixed. Guard: `tests/test_camera_flight_crosses_to_worker.py`.

## What was seen

Found in the operator's log while looking into R-302: `Can't pickle local object terrain_floor.<locals>.floor`, twice,
then the engine worker was off for the rest of the run and the Visualizer ran in the saver's own process. Nothing showed
on screen; the cost was smoothness for the rest of the session.

## Cause

A camera flight carries the ground the eye must stay above as a function. Neon Lake's holds its whole land and cannot be
put in a message to another process. The view message failed, the worker was restarted, the next key failed again, and
two failures turn the worker off.

## Fix

A flight crosses without its floor, and the side that receives it puts its own back from the settings it already holds
(`view_orbit.local_view_record`, both directions; the view records are applied last). A flight whose floor nobody put
back fails loudly instead of letting the eye sink through the ground.

## Lesson

A record that crosses to the worker holds plain data only. The test sends every framed mode's flight through the real
message form, because the mode whose floor is a simple number never shows this.
