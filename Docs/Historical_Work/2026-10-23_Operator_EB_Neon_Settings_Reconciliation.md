# HISTORICAL WORK: the operator's Extruded Bubble, Neon Lake and Settings findings (23 October 2026)

## Summary

A source-only reconciliation of what the operator saw on 23 October. Extruded Bubble has since been accepted and its
gates closed, Neon Lake's additions are built, and Settings remembers one editing path
([bucket persistence](../Architecture/Settings_Bucket_Persistence_Contract.md)). The observations are kept as
reproductions for a related regression. Nothing here is a task or a rule.

## Index

- [Extruded Bubble falsifiers](#extruded-bubble-falsifiers)
- [Neon Lake and Settings](#neon-lake-and-settings)

## Extruded Bubble falsifiers

- **Lighting.** BEAM had returned to its earlier, good look and was the reference; SCENE looked like BEAM and lacked
  matching controls (source, end, direction and area with a physical meaning).
- **Stream Speed and drift.** Changes showed mainly on newly emitted bubbles; long-lived ones kept their old velocity.
  The test: follow stable ids alive before a tempo change and ids admitted after it, through slow, fast and slow, down
  to pixel displacement. Faster births or camera motion do not count.
- **Bounce.** Too weak, and pairs collided again and again: trace pair ids, contact, impulse, separating velocity and
  the next contacts. A cure separates smoothly, with no teleport or substep spam.
- **Response.** P1's large and small bubbles reacted generally well but not perfectly; the Bubble and Extruded Bubble
  floor behaviour differed.
- **Targets.** The original target images are in
  [Targets/Originals](../Reference/Extruded_Bubble/Targets/Originals): every preset is a true 3D world with a movable
  camera, never screen-space cheats.

## Neon Lake and Settings

- Asked then: the shared framed camera with hints, near-flat horizon views without entering terrain or water; a square
  terrain editor over the same heightmap with unchanged strokes; layered water and water glow. Built
  ([Neon Lake](../Reference/Neon_Lake_Basin.md)); the oblique editor preview was optional and is not built. Only presets
  1 to 4 were then thought worth studying.
- Settings remembered one open bucket per scope, so several across pills and modes. The intent is to return an editor to
  the same pill and editing section and nothing else.
