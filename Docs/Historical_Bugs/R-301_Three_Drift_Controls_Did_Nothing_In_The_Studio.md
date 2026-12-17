# R-301: Three of Extruded Bubble's Drift controls did nothing in the Studio (2026-12-17)

**Status:** fixed. Guard: `tests/test_studio_population_drift.py`.

## What was seen

"EB drift is only that it does not apply in studio for some reason" (operator; first noted 30 Nov as "Drift applies only
to big and small bubbles, not to microbubbles"). Free Microbubble, Marine Snow and Particle Drift at their maximum left
the Studio's picture identical to the pixel. The screensaver was right all along.

## Cause

The native core solves those three populations' drift itself, from geometry a stream writes into an arena, and a frame
only names geometry its stream's arena holds. Two kinds of stream opened one: the engine worker's, at its configure, and
the in-process mailbox's. The Studio's preview is a third kind, with neither, so every family was left out of its
frames. So were those of every capture: preset tiles, Copy Frame and the media tools.

The route did log it, once per run and as a warning about a "label namespace". The plan had guessed at the cause from
the code (most presets have the microbubble slider at 0) and proposed rewording a hint.

## Fix

Each preview is a stream of its own (`PreviewDriftStream`, held by `native_capture._Frames`): its own namespace, arena
and history, so a tile drawn beside the live preview takes nothing from it. A replay (a scrub back, a changed setting)
runs a new simulation whose step numbers begin again, so the stream starts over with it. Nothing changed in the
screensaver's streams or the simulation.

## Lesson

When state moves from the frame into something a stream must own, list every maker of frames, not only the two the
screensaver has. "It works in the saver but not in the Studio" is a missing owner before it is a setting.
