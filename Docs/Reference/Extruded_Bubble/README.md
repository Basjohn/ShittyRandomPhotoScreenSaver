# Extruded Bubble: the builder's page

Extruded Bubble (mode id `extruded_bubble`) is an accepted baseline: a framed 3D scene of glass bubbles in water, with
its own logical simulation. Optional scenery has its own pages: [Kelp Habitat](Kelp_Habitat.md) (the rock and kelp),
[frost and ice](../../Tasks/Design/N6_8_Frost.md) and the lanterns
(`rendering/gl_programs/extruded_bubble_lanterns.py`). Work starts from a concrete fault or an entry in
`Current_Plan.md`.

## What it must be

- [Target](Target.md): the mocks (section 1), how it reacts (section 2), the operator's product rules (section 8).
- **Its own mode** (operator 18 Oct): 2D Bubble is a guideline only; no code, settings or projection is shared, and
  2D Bubble is never changed for it.
- **A preset is a whole scene** from every direction the camera can reach (section 8).
- No seabed (the shelf is the Kelp Habitat's own choice) and no near-lens blobs, ever (operator, 14 Nov).
- The world never follows the camera: populations are world-fixed, nothing is copied, rehomed or respawned to fill a
  view, and alpha, not radius, fades a bubble.
- Perspective is the only projection.
- **The ice on the bubbles is the one of 23 Dec 2026** (`98ae1a2e9`; operator, 26 Dec: "The first image is better than
  all the work any of you have done"). Nobody changes its look without the operator's word; on their word only its place
  changed, to the side turned from the light. A change that has to touch it (cost, a defect) is shown beside the
  pictures of 23 Dec at the same places
  (`.artifacts/evidence/visualizers/extruded_bubble/ice/20261223_shell_frost_fourth/`), and if it is not plainly as good
  it does not go in.

## Owners

| Part | Where |
| --- | --- |
| Controls | declared in `core/settings/visualizer_mode_settings.py` (its own set), edited in the Studio (`ui/studio/extruded_bubble_adapter.py`) |
| Simulation (CPU, the sole logical clock) | `widgets/spotify_visualizer/extruded_bubble_simulation.py`, `..._geometry.py`, `..._drift.py`, `..._wake.py`, `..._ice_lumps.py` |
| Capture and fences | `widgets/spotify_visualizer/extruded_bubble_frame_runtime.py` |
| Scene values from the snapshot (no GL) | `rendering/gl_programs/extruded_bubble_scene.py` |
| Numbers the steps and the shaders share (no shader text) | `core/extruded_shelf.py`, `core/extruded_ice.py`, `core/constants/extruded_bubble_world.py` |
| Shaders and native program | `rendering/gl_programs/extruded_bubble_*.py`, `rendering/native/extruded_bubble_*.py` |
| Breathing shared with Waveform's Bead | `widgets/spotify_visualizer/large_body_breathing.py` |

The simulation is pure and deterministic for a recorded clip, and owns only what music and collisions move (large and
mid bubbles). Bead chains, fizz, small bubbles and particles are made on the GPU from fixed seeds, the logical time and
the snapshot's numbers: no per-bead CPU work. No renderer-owned clock or simulation.

## Contracts that hold

- **Audio.** The body bands are Extruded Bubble's own feed, independent of Dynamic Floor and normalised to the 256
  block (`get_extruded_bubble_body_bands`): with 2D Bubble's feed and the floor off, the lanes sat on their ceilings.
- **Fused bubbles** ease to 0.72 of the touching separation over 0.35 s and are laid out from the drawn radius.
- **Near the camera** one module holds the rule for the simulation and the drawing
  (`widgets/spotify_visualizer/extruded_bubble_lens.py`); the simulation gets the drawn card's own camera.
  - *Held small* (the ice scene and the kelp shelf): a bubble and its trail are drawn smaller the nearer they are, by
    its steady radius. Bubbles touch, fuse and bounce as they are drawn, each at its own hold, so joining changes no
    size and no place.
  - *Let go* (every look): one in the picture that the lens would dissolve, now or .45 s on, fades out within .55 s and
    never comes back; another sets out at the inlet. One that only softens stays. All of it, and the glass's own fade
    there, reads the steady radius, a fused bubble's too, so no beat switches it.
- **At the surface** (a Sunlit Surface with a rising stream; `_meet_surface`): Leaves Below Surface says how far under
  it a bubble starts to go, by its top and its steady radius, as a share of the water's depth; at 0 when its middle is
  there. Surface Fade is how long it takes. Both hold for all three ways: an even fade, Fade From The Top (soft) and
  Dissolve At The Surface (a wet edge). In the last two what stands above the surface is gone already, and the edge runs
  over what is *seen* of the bubble: from below its very top is hidden, and an edge that set out there came late. Which
  bubbles leave is decided in the world, never by the camera, so one near the eye is drawn before the ceiling long
  before it is there: a larger Leaves Below Surface shortens that and lets far ones go lower.
- **A swell carries a big bubble on** (`_carried`; 0 leaves the stream's pace): grown to all sides alike its rear edge
  came back on every beat, and held large it went slowly for its size, so it seemed to stand. Swell Push moves its
  middle on by what its edge goes either way, growing and shrinking, eased over .6 s, about as long as a big one takes
  to shrink: given out faster, or for the growing alone, it is over at once and the front edge runs backwards in every
  fall. Swell Pace quickens stream and drift by as much as it is larger than its nominal size. A
  formation goes by its largest; births and the farewell at the lens reckon with the pace.
- **Soft Fall** (`display_radius_filter.soft_fall`, large bubbles, 0 = off): Decay lets a held size
  go at its full speed at once; with this the fall gathers it, five times as gently, and a swell arrives as early and as
  large as ever. The filter before it stays whole: without its band every tremor of the music comes through and each
  swell has a corner at its top. A preset with it at 0 draws the same to the bit.
- **Motion, framing, rays.** The Motion section and per-layer speed (1.2a), the framed viewport (1.3) and the ray
  control model (1.5) of the [motion plan](Motion_Reactivity_Viewport_Plan.md).
- **BEAM and SCENE** (Emission Geometry and Lighting Coverage, independent choices). BEAM keeps the
  Source to End patch and the accepted broad fan at width 1x; no lateral cone or world-field march on it. SCENE emits
  from the faces the Source selects and keeps the same identities, followers and counts; switching never deletes or
  moves a living bubble.
- **SCENE light extent** (`scene_light_support`, one owner for the shaft shader and both editors): a Surface light
  enters through the water surface only and Ray End's depth is its reach (fade 0.9x to 1.3x); a Deep light stays at
  Light Source, with Light Source to Ray End its range (0.5x to 1.1x) and aim; a zero range leaves the light
  unshaped. `tests/test_extruded_bubble_scene_light_extent_gpu.py`.
- **The strict Settings retirement barrier** is never lengthened or bypassed.

## How to prove a change

[Visualizer Proofs](../../Guides/Visualizer_Proofs.md) is the method. This mode adds:

- Use the recordings in `logs/visualizer_recordings`, against accepted 2D Bubble at the same moments for response;
  2D with Dynamic Floor on, Extruded Bubble with it off.
- Change one thing at a time; follow the same bubble ids from band to logical value, snapshot, uniform and pixel, and
  say where the first mismatch appears.
- Judge fades, bounces, judder and speed in motion, never from stills.
- Draw every scene again after a change to a shared part: a fill lowered for the giants of the deep scenes dimmed every
  bead stream, and only the sheet of all scenes showed it.
- Match a mock layer by layer, its own subjects at their places and sizes in pixels, at full zoom. Terms patched one by
  one into a scaled picture pile up against each other. Where the eye is unsure, measure: a zone's brightness against
  the water beside it, open water's colour by region, over several moments of a song and never one.
- Find a haze by taking parts away before retuning the suspect: what looked like the shafts' was flecks of the surface,
  the grey corners were giants out of focus.
- An option added to an expression of a shader leaves that expression as it stands and adds only the difference in a
  branch of its own (`colour += (new - old) * amount`). Rewritten, the compiler rounds it otherwise and the pictures
  with the option at 0 move.
- A scene from the lab becomes a preset value by value, each in the space it was authored in and through its control's
  `admit`, and is proved over the real activation. A look that cannot be reached is a missing control or a wrong
  mapping, never a hidden value.
- Harnesses: `tools/waveform_studio_capture.py --mode extruded_bubble`, `tools/visualizer_replay/`
  (`eb_control_audit.py`, `extruded_bubble_traces.py`, `eb_collision_probe.py`),
  `tools/labs/extruded_bubble_ice_stage.py`. Tests are `tests/test_extruded_*.py`; run only the named ones.

## Performance rules

The builder proves a saving with the keyed pictures (same pictures) and measured cost
([Visualizer Proofs](../../Guides/Visualizer_Proofs.md)); the auditor checks them; the lead merges.

- Time each draw by its program first: the suspected pass is rarely the whole story. An early exit that looks free can
  be small and inexact at once.
- Drop an instance of size 0 before any smallest size is applied, or every one left out becomes a shaded dot; and never
  work out a fragment whose result a later blend replaces whole.
- Preserve existing EB appearance, underwater scattering, glass, highlights, blur, reflections, motion history,
  composition, musical response, breathing, identity, continuity, fade, and frame pacing. No reduced simulation
  precision/rate, particle counts, sample counts, resolution or quality as a *claimed* optimization. Such reductions may
  be used temporarily as diagnostic ablations only; restore them.
- **Lossless implementation improvements are unconditional implementation work, not user-facing quality knobs.** If the
  accepted result can be produced more cheaply with no meaningful fidelity/reactivity loss, make that the implementation
  and measure it; do not hide it behind a new setting.
- **Fidelity/performance controls are a secondary deliverable, never an optimization escape hatch.** First exhaust and
  measure no-visible-loss improvements for the affected subsystem. Adding or planning a quality control does **not**
  close that subsystem's performance investigation; the accepted High/reference path must still be optimized
  independently.
- Any measured, worthwhile fidelity/performance trade-off that the operator chooses to expose belongs in **Settings → 3D
  Visualizers** under that visualizer's quality card (no Custom tier exists: `Visualizer_Reference.md`). Keep
  Auto/High/Balanced/Performance uncluttered; show subordinate controls only within a compact per-visualizer reveal, so
  future 3D visualizers do not turn the tab into a permanent wall of controls. Preserve one Settings/capability/CUSTOM
  ownership path rather than adding EB-local UI authority.

## Target and lab registry

`asset_manifest.json` owns each current target path and its `lab_recipe` identity. Renamed originals were
reconciled by exact SHA-256 equality to the historical inventory, not by guessed preset order. In particular,
`Preset1Goal.png` is the original ExBubble3, while `AchievedPreset2Goal.png` is the original ExBubble1.
Goal filenames are operator assignments; historical recipe identities do not renumber mutable production presets.

| Current target | Historical lab recipe |
| --- | --- |
| [AchievedPreset2Goal](Targets/Originals/AchievedPreset2Goal.png) | ExBubble1 |
| [ExBubble2](Targets/Originals/ExBubble2.png) | ExBubble2 |
| [Preset1Goal](Targets/Originals/Preset1Goal.png) | ExBubble3 |
| [Preset4Goal](Targets/Originals/Preset4Goal.png) | ExBubble4 |
| [Preset5Goal](Targets/Originals/Preset5Goal.png) | ExBubble5CameraAbyss |
| [Preset6Goal](Targets/Originals/Preset6Goal.png) | ExBubble5Cameradown |
| [Preset7Goal](Targets/Originals/Preset7Goal.png) | ExBubble6Diagonal |

The executable composition lab `tools/labs/extruded_bubble_lab.py` resolves paths through that registry before
creating GL resources. Missing/duplicate associations fail loudly; archived lab output is never substituted.
Archived recipe payloads may be absent from slim handoffs and are not required by the current executable lab.

## History

[Investigation](../../Historical_Work/Investigation.md) (attempts and rejected ways),
[target attempts](../../Historical_Work/Extruded_Bubble_Target_Attempts.md),
[acceptance runbook](../../Historical_Work/Acceptance_Runbook.md),
[lighting repair](../../Historical_Work/Lighting_Authority_Repair.md),
[SCENE emission](../../Historical_Work/Scene_Emission_Candidate.md),
[visual audit](../../Historical_Work/Visual_Audit_2026-10-20.md) and
[source audit](../../Historical_Work/Additional_Source_Audit_2026-10-22.md).
`asset_manifest.json` holds original paths and hashes of the target and lab files.
