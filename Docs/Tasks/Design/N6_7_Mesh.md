# N6.7 · Dense procedural geometry

## Summary

The checklist for dense procedural geometry using Vulkan mesh shaders (the last of step 10's primitives), proved by a
native harness. It verifies capability plumbing and refusal, adds mesh and task shader compilation, owns the pipeline
inside the existing frame graph, and runs a deterministic triangle-count scene. Waveform's stones use it, the ice
ceiling's plates are next (26 Dec), and Concrete Rain may.

## Index

- [Scope and status](#scope-and-status)
- [How the core draws one](#how-the-core-draws-one)
- [What a mesh pass may ask for](#what-a-mesh-pass-may-ask-for)
- [Stones, its first use](#stones-its-first-use)
- [The ice, its second use](#the-ice-its-second-use)
  - [What the core learns next](#what-the-core-learns-next)
- [Proofs owed with a mode](#proofs-owed-with-a-mode)
- [New-mode views after harness admission](#new-mode-views-after-harness-admission)

## Scope and status

[Molten Crown concept](Mockups.md#melt-pool) · [Kerbside](Mockups.md#concrete-rain)

**Step 10 closes with this native harness (operator, 16 Dec: every planned primitive before Melt Pool).** [Concrete
Rain](../../Future_Work/Concrete_Rain.md) is the first new mode (operator, 22 Dec) and may use it where the street gains
from it; [Melt Pool](../../Future_Work/Melt_Pool.md), planned after it, is deferred. Preserve the separate compatibility
cases in [Primitives](../../Reference/Primitives.md). Fidelity can justify admission.

- [~] Verify existing capability plumbing in `native/core/src/vulkan_context.cpp`, `host_adapter.cpp` and
  the mesh round of `device_loss_check.py`. Distinguish advertised, enabled, command-resolved and usable.
  Check actual output and workgroup limits. Require mesh support, and task support only for a task stage.
  Use `device_without_mesh_shader` to prove refusal before any raw pipeline creation.
- [ ] Give the product the answer before a device exists: today it comes from the first hosted window's device, so
  Settings opened on its own cannot grey a mesh shader control until a Studio or display window has run. The core reads
  it from the chosen physical device when the instance starts; `quick_backend_abilities` in
  `rendering/quick/bootstrap.py` is the one reader.
- [~] (`tools/regen_qrc.py --shaders` runs it; `--shaders --check` reports a stale pack.) Add Vulkan-only GLSL .mesh and
  optional .task compilation to SPIR-V with SPV_EXT_mesh_shader, validation and embedded native packs. Include an
  intentionally invalid source and an over-limit declaration. Keep ordinary .vert/.frag/.comp QSB validation unchanged.
  Check the packaged shader identity.
- [~] In the existing `frame_driver.cpp` and `mode_content.cpp` pass graph, own pipeline/layout, descriptors,
  compatible render pass and deferred retirement on the core device. Warm outside visible draws. Declare
  ExternalContent, call beginExternal(), then obtain the current command buffer. Record, endExternal() and
  prove the next ordinary pass still draws. No extra device, window or submit loop.
- [~] (`native/core/python/mesh_shader_check.py`; costs still owed on a quiet GPU.) Run one deterministic triangle-count
  scene with distinguishable output regions. Check expected coverage, empty and boundary workgroups, invalid dispatch
  refusal and clean Vulkan validation. Record CPU preparation, GPU median/p90 and tail, output density and memory.
  Retain the failure controls with the harness.

## How the core draws one

Lead, 22 Dec, before code.

- **A pass, not a new kind of pass.** A geometry pass may name a `mesh_shader`: its mesh stage, optionally its task
  stage, and how many workgroups to start (numbers, or names filled as a compute entry's are). Target, depth, blend,
  order, skip and warm-up stay the pass's own, so nothing else in a mode's program learns a new idea.
- **The fragment pack declares everything.** It is baked by `qsb` as ever, so its block, samplers and storage are
  checked and filled as in any pass. The mesh and task stages may use those same bindings and no others: blocks,
  storage streams and, since ABI 95, samplers.
- **The core makes ready what they read** (ABI 95). Before a run, outside any render pass, one barrier brings every
  texture and buffer its mesh passes read to the stages that read it, and only what is not there yet; Qt's own record of
  each is brought up to date, so Qt's next use and its deferred deletion are right. Then `beginExternal()`, the core's
  own pipeline and descriptor set (one per frame slot, rewritten only when what it names changes),
  `vkCmdDrawMeshTasksEXT`, `endExternal()`. Only a run that holds such a pass is opened with `ExternalContent`. Until
  ABI 94 Qt made the textures ready, for fragments only, by an ordinary pipeline of the same bindings that drew nothing:
  where a pass draws its mesh form that pipeline is no longer made, the stones' neither. Their vertex form draws where
  there are no mesh shaders, as ever.
- **Compiling.** `qsb` knows no mesh stage. Its source is GLSL beside the others; `tools/mesh_shader_bake.py` compiles
  it with the `shaderc` of an installed Blender or Vulkan SDK and commits the SPIR-V, with its source's hash, beside the
  `.qsb` files. No build and no user needs the compiler, and Linux ships the same bytes.
- **Refusals.** The core reads the SPIR-V before a pipeline is made: its stage, workgroup size and outputs against the
  device's limits, its bindings against the fragment's. A new mesh pass gets no second, vertex-drawn form ([one version
  of everything](../../Guardrails.md#non-negotiable-boundaries), operator, 26 Dec). The stones have one, which OpenGL
  draws: it stays and keeps working.

## What a mesh pass may ask for

ABI 95 (26 Dec), for whoever draws with it. Everything is said in the pass and checked when its program is loaded; what
does not fit is refused by name.

- **It stands alone.** `PassGeometry(mesh_shader=MeshShader(...))` with no `vertex_pack`, `vertices`, `instances` or
  `mesh`. No vertex shader and no ordinary pipeline is made. On a device without mesh shaders the mode refuses, with the
  reason. The fragment's text then declares every block, storage stream and sampler its mesh and task stages read, at
  the same bindings and also where it does not read them itself: the core knows a resource by the packs.
- **A depth-only first run.** `MeshShader(..., depth_first=True)`: the same task and mesh stages first draw depth alone,
  then the pixels whose depth is equal are shaded. Neighbouring passes of one target that ask for it draw all their
  depths first, so one hides the other. The mesh stage writes its position as invariant:
  `out gl_MeshPerVertexEXT { invariant vec4 gl_Position; } gl_MeshVerticesEXT[];`. The pass writes depth, tests `less`
  or `less_equal`, replaces in every attachment (nothing shines through), and a fragment that discards declares
  `layout(early_fragment_tests) in;`. "Replaces" is the word `"replace"`: a `BlendState` of one and zero counts as
  blended and is refused. What the task stage hands over is best whole numbers (a cell, a fineness), so both
  runs start from the same. Where two surfaces lie at exactly the same depth, `less` shows the last of them drawn, a
  plain run the first; `less_equal` gives the same picture either way, to the bit. **When it pays:** where pixels are
  dear and many are hidden (the harness's: 185 to 52 us, at four samples 206 to 87). Every body is made twice, so
  where the bodies are the cost it loses, [as on the stones](#stones-its-first-use). Time it before keeping it.
- **A texture in the task or mesh stage.** Declare the sampler in the fragment too, at the same binding, and bind it in
  the pass's `samplers` as ever: the core finds the read in the stage itself. There are no derivatives there, so read it
  with `textureLod` or `texelFetch`.
- **A value for each triangle.** In the mesh stage `layout(location = 3) perprimitiveEXT out int vBody[];`, in the
  fragment `layout(location = 3) PER_TRIANGLE flat in int vBody;` (`flat` for whole numbers), in the pass
  `MeshShader(..., per_triangle=("vBody",))`. Such a pass stands alone. `PER_TRIANGLE` is written just so:
  `tools/regen_qrc.py --shaders` bakes a fragment that has the word with both compilers into one pack, where Qt's gives
  the declaration and the mesh stages' the code. It is a file beside its mesh stage, not a text made in memory: only the
  list beside it (`mesh_shaders.json`) tells a stale pack on a machine without the compiler.
- **Its time.** `stage_control` `time_scene_run_parts` beside `time_scene_passes`: a run is told as its opening, each
  pass (`run_draw`), each depth-only run (`run_depth`) and its closing resolves, each from the end of the one before to
  its own end, so they add up to the run.
  `tools/visualizer_replay/native_stream_cost.py --stage-control time_scene_run_parts --out ...` lists them by pass
  name.

## Stones, its first use

Rain Slick's ground, then Concrete Rain's gutter and broken kerb. `rendering/gl_programs/stones.py`, no mode's name in
it.

- **The floor plane is the water.** Ground gets a real height over and under it (`pooledHeight`, already in
  `wet_ground.py`): banks stand above the plane, stones poke through shallow water, and the shore is where they meet. No
  mask draws it.
- **Three sizes, packed:** grit everywhere, pebbles, a few big stones. Each is a fixed cell of the ground, so nothing
  slides or pops. A stone is a ball cut by a few random planes, its edges worn round by water. The
  mesh gives the outline; the fragment works out the same cuts, so faces stay crisp on few triangles.
- **The task stage** starts one group per tile of cells. It drops tiles out of view or under water, and picks one of six
  finenesses for each stone by that stone's own size on screen (`LEVELS`), the largest in wedges, so that every outline
  stays within about a pixel of round. A stone's sides fall away to the ground as the bank it lies in: straight down, a
  far one alone stood as a post. Tiles come nearest first; of a tile's stones the finest come first, and of one fineness
  the nearest (26 Dec). The vertex form draws the two larger grades at one fineness: the fallback, and the A/B. Stones
  shrink to nothing toward the distance, where today's textured ground takes over.
- **Light:** black rock with a wet coat. A face shows the ribbons' picture from where its own mirrored ray points; the
  ribbons' light falls on it from their side; the gaps between stones are dark.
- **As built, 22 Dec, `[~]`:** Rain Slick. One the water all but covers is left out (its flat top lay there like a
  chip); shore light is as thin as the water that climbs a stone; below its widest ring a stone is grit; large faces
  shine softly.
- **Judged** by the plate beside it, whole shape first. **Cost** at 4K against the same preset without stones: 0.6 ms
  hoped for, 1 ms the most, measured on a quiet GPU.
- **Measured 23 Dec: about 12 ms of Rain Slick's 15.9.** The clip to the item may throw a pixel away, so the driver
  tested depth after shading, and every stone and every wide foot under another was shaded in full. The stones' fragment
  now tests depth first (`early_fragment_tests`) and the nearest tiles are drawn first: the whole preset takes about 8.5
  ms at 1785 MHz, where it took 15.9 at 2775, with the same picture.
- **Measured 26 Dec, each pass by itself (ABI 95, 4K, about 2760 MHz):** the stones 2.3 ms of the record's 7.2, the
  floor 2.8. Without the second pipeline beside them they take what they took (2.3), and the picture is the same to
  the bit. **Drawn depth first they take 3.05 ms** (1.5 their depths, 1.6 the rest) and the record 8.0, so they stay
  as they come: nearest first already hides most of them, and the second run makes each stone again.
- [~] **Still over the ceiling of 1 ms.** Timed 26 Dec at 4K, every form as a pass of its own in one program. A game
  held most of the card, so each form is judged by its least blocks. The stones took **2.02 ms**: .28 to make them all,
  .21 to give out their 7.1 million triangles, .67 to lay 12.7 million pixels over each other in one plain colour, .86
  to shade those. Making the stones is a quarter of it, not most, as this page had guessed.

| Form, each by itself | ms | Its picture |
|---|---|---|
| As it was | 2.02 | |
| The nearest stone of a tile first: 6.8 million pixels, not 12.7 | 1.70 | the same but for 1,046 ties in depth, looked at and accepted |
| No grain read where a pixel is all ground | 1.92 | the same |
| The mist read once, not twice | 1.94 | the same |
| Each stone as fine as its own size asks for, not as its tile's largest could: half the triangles | 1.54 | outlines move a little |

- **Built in, all four** (timed as built, 26 Dec, by the least drawings): 2.01 ms before, 1.68 with the nearest first,
  1.60 with less shading, **1.36** with each stone's own fineness. Blind, an auditor could not tell the last from the
  one before in any of three moments; motion was only counted (as many stones change fineness a frame as before).
- **Tried, and it brings nothing, so not again:** handing the ground or the whole stone from the task to the mesh
  stage; the corners from a table made once; dropping single stones out of the picture; workgroups of at most 64
  corners; corners that carry less; grit whose feet end sooner; asking only the ribbons that are there for their
  light; no look into the mirror where the coat shows nothing. Dropping triangles that are turned away, out of the
  picture or between two samples **costs .4 ms**: the card does that faster by itself. Depths first cost .75 (above).
- **What the remaining 1.36 ms are:** about .35 the stones and their triangles, about 1 the 7.3 million pixels still
  shaded, each with five looks into the mirror and the noise of its grain or its ground. Under 1 ms leads only through
  the pixel: the noise from the floor's own maps, one look into the mirror for the three soft ones. Both change the
  picture, so they need an eye.

- [ ] **Two small faults of the own fineness**, for whoever next works on the stones (audit of 26 Dec; not seen at real
  size). *Shade:* a coarse stone takes its height straight across the triangle (`vLocal.y`), so `open` is too small:
  changed pixels are up to 5 % darker, the stony ground .1 to .4 %, the brightest specks 8 to 9 % fewer. Take the height
  from the cut ball (`stoneFace`, already worked out there). *Foot:* a stone's bank can be far wider than the stone, and
  the fineness goes by the stone; choose by the wider of the two where the grit is gone. Both need a look and one
  timing.
- [ ] **Seen in the stones before and after alike** (Visual Auditor, 26 Dec, at 3x): bright dashes in steps at the
  water's edge; large stones like cones with pointed tops and hard creases where they cut into each other; a checkered
  weave on the ground near the ribbon. Places in `.artifacts/evidence/performance/stones/20261226_after/AUDIT.md`.

## The ice, its second use

The operator always meant the ice surface to use mesh shaders and to improve our mesh shader work by it (26 Dec). So the
ceiling of [Extruded Bubble's ice](N6_8_Frost.md#whole-scene-first) is judged on two things: its picture, and what every
later mesh gets from it.

- [~] **The ceiling's plates and ridges are mesh shader bodies.** The height map stays as the thin ice behind them. The
      means hold (26 Dec, round nine): every plate and block is a body cut by 22 planes with worn edges, all made once
      into a buffer that the map, the stages and the pixels read. Planes give knife edges, so they stay for broken
      blocks; the great masses become finely divided bodies whose underside and rim are moved in the mesh stage, divided
      by size on screen. Then the light.
- [ ] **One shared body.** Cutting by planes, worn edges, tiles with their culling, fineness by size on screen and
  nearest-first order become one text without a mode's name. Stones and ice both use it; the stones' picture stays.
- [ ] **The core learns what the ice asks for.** Its builder lists what a mesh pass cannot do today with what each would
  bring in picture or time (first candidates: a texture read in the task or mesh stage, tiles hidden by nearer ones
  dropped, a depth-only first run). What is worth it goes into the core's line of the plan at once.
- [x] **A new mesh pass may stand alone** (ABI 95): until then the core demanded a vertex form beside each. A pass that
      has one, as the stones do, keeps it.
- [ ] **The gain goes back to the stones,** still over their ceiling of 1 ms. ABI 95 gave them one pipeline fewer and
  no time; what they need is in [their own list](#stones-its-first-use).

### What the core learns next

The list of the ice's builder, weighed by the lead (26 Dec). One job and one build (ABI 95), proved on Windows the same
day under the validation layer with its shader-access checks, which see a barrier missing before a mesh or task stage
(`mesh_shader_check.py`, 214 checks, `.artifacts/evidence/native_core/mesh_shaders/20261226_abi95_barriers`), and in
main since then; [what a mesh pass may ask for](#what-a-mesh-pass-may-ask-for) says how each is used.

- [x] **A mesh pass without a vertex form.** A dead shader and its pipeline go; the stones keep theirs.
- [x] **The GPU's time for each pass inside a scene run.** The timer named the whole run by its first pass,
  so plates and water could not be told apart. First in the job: the next two are judged by it.
- [x] **A depth-only first run of the same mesh,** so that hidden ice is never shaded. The stones lose by it
  and do without.
- [x] **A texture read in the task and mesh stages** (made ready for them, not only for fragments): outlines from a
  stored pattern in place of noise, and the Ice Sheet setting draws the plates back by the map.
- [x] **Values for each triangle to the pixels:** a body's number goes once, not with every corner.

These wait until the timer shows that they pay:

- [ ] Bodies hidden by nearer ones are dropped before they are made, by an earlier depth picture.
- [ ] The number of groups comes from the GPU (475 cells start a task group today, also those out of view).

## Proofs owed with a mode

Melt Pool was to give these; it is deferred, so they are owed with Waveform's stones, the first mode that draws this
way.

- [ ] Prove real producer/consumer barriers, bounds, resize, retirement, device loss/recovery and fidelity
  against its authored goal with the mode. Show a precise availability reason on unsupported devices.
  There is no OpenGL twin and no form for devices without mesh shaders.
- [ ] The same proofs for the second mode that draws this way, Extruded Bubble's [ice
  ceiling](N6_8_Frost.md#handover) (`ice_masses`, 26 Dec). Known so far: its pictures, its cost and that nothing changes
  with the ice off. It has no buffers of its own, so barriers matter for its map, which compute writes and the water and
  the light read. Not shown yet: resize, retirement, device loss.
- [ ] What the ceiling and Waveform's stones share becomes one text without a mode's name.

## New-mode views after harness admission

The shared camera and Settings owners already exist. Neither new mode supplies a current production
control set. Register the following mode-specific controls through the typed route in
[shared proof](README.md#shared-proof-for-primitive-sheets) when its mode is admitted.

- **Deferred with its mode: [Molten Crown · Melt Pool](Plates/Melt_Pool.jpg).** Build the circular rim, pillars and
  chamber as [retained geometry](N6_2_Geometry.md). Frame the liquid low enough for a distinct front lip. Use [surface
  state](N6_1_Surface.md) for a bounded viscous mound, direct N6.7 detail to its thin crests and add sparse detached
  droplets. Expose damping, crest limit, emission tint, roughness and onset threshold. Hold camera and chamber fixed.
  Remove transient input and verify the crest rejoins the pool without seams, displaced reflections or a new background.
  Follow [mode gates](../../Future_Work/Melt_Pool.md).
- [ ] **[Kerbside · Concrete Rain](Plates/Concrete_Rain.jpg).** Frame a raised kerb, drain, downpipe
  and crosswalk in a bounded street. Keep warm windows and cool distant lights fixed. Use N6.7 where
  close relief or crown silhouettes warrant it. Vary [wet receivers](N4_d_Receivers.md) by surface,
  connect local impulses to crown, rebound and ripples, then expose density, impact energy, damping and
  reflection disturbance separately. Compare quiet and busy impacts, suppress bursts with gutter flow
  intact, then orbit to check depth and reflected light against the [street brief](../../Future_Work/Concrete_Rain.md).
