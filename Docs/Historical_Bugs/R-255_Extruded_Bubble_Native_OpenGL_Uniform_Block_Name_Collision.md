# R-255: Extruded Bubble's native trails and beads programs could not link on OpenGL

**28 November 2026. Fixed in the native shader composer (`097e5eb7b`, packs rebaked, no module change); found by
N5.6's first native-OpenGL rule (a) smoke ("P, T and C").**

It came back in another mode on 24 December: [Again](#again-waveform-drew-nothing-on-opengl).

## What happened

Extruded Bubble's native packs (`rendering/native/extruded_bubble_shaders.py`, baked by `tools/eb_native_shaders.py`)
are the Python renderer's GLSL with each program's block members renamed. The Python texts declare their uniform
blocks anonymously (`uniform EbTrails { ... };`). Qt's shader baker turns each block into SPIR-V, and SPIRV-Cross then
writes the OpenGL translation as `uniform <Struct> _<SPIR-V id>;`. Each stage is translated on its own, so the ids are
per stage. The trails program's vertex block `EbTrails` and its fragment block `SrpssConventions` both came out as
`_449`, and the beads program's `EbWakes` and `SrpssConventions` both came out as `_1061`.

OpenGL links uniforms across stages by name. Two different struct types under one name make the link fail ("struct
type mismatch between shaders for uniform (named _449)"), so the trails pipeline could not be created, and the whole
native content build failed. Vulkan was unaffected (SPIR-V binds blocks by set and binding). Layer L (record identity)
never creates pipelines, and the Python renderer compiles its own GLSL text, so nothing found it before the first
native OpenGL draw.

## The fix

The composer now gives every anonymous uniform and storage block an instance name derived from its block name
(`blk_<Block>`), the same in every stage. Each member is reached through a `#define <member> blk_<Block>.<member>`,
so the Python arithmetic stays as written. SPIRV-Cross keeps a declared instance name, so the GL texts declare
`uniform EbTrails blk_EbTrails;` and `uniform SrpssConventions blk_SrpssConventions;`. The core ignores instance names
(it reflects blocks by binding and member), so no module change was needed.

## Proof

- `tests/test_native_eb_shaders.py::test_no_program_declares_one_opengl_uniform_name_with_two_types` reads every
  baked pack's GL translations (GLSL 430 and 460) and refuses a name declared with two types. It failed on the old
  packs (trails `_449`, beads `_1061`, both versions) and passes on the rebaked ones.
  `test_every_anonymous_block_is_named_alike_in_every_stage` checks the composer step itself.
- An offscreen GL 4.6 link of all 12 programs and the 3 sorted fragments: all link
  (`.artifacts/evidence/native_core/n5_6/20261128_gl_block_names/keep/link_after.txt`). The failing build's item
  state is kept beside it (`build_state_before.json`, "pass 'trails': its pipeline could not be created").

## Rule

A native pack whose stages share any block declares that block with an explicit instance name. A test over the baked
packs' OpenGL translations refuses one global name with two types. Never rely on SPIRV-Cross's per-stage
auto-numbering to stay apart.

## Again: Waveform drew nothing on OpenGL

**24 December 2026, cured the same day; packs baked again, no module change. It was there since 22 December
(`7aa3978db`, Reflection Style).**

Whoever chose OpenGL as the Graphics Backend, or fell back to it, had an empty Waveform card, with the default settings
too (seen in hidden captures, not in a running saver). The pass that gathers the ribbons' picture for the floor
(`cloth_mirror`) is in every look's program. Its vertex stage's `SrpssConventions` and its fragment's
`WaveformClothMirror` were both baked as `_19`, so OpenGL refused the link and the whole build failed with it. None of
Waveform's blocks had ever been named: 55 packs rested on numbers staying apart. Vulkan never noticed, and nothing drew
this mode on OpenGL after that change.

Now `waveform_shader_files.instanced` names every block of the written files (`blk_<Block>`) and writes each member
behind it where it is read. The other modes put a `#define` after the block instead; Waveform's pass files already
define the same members to their pass's names, and that define now renames the member behind the instance as well.

- The SPIR-V of all 55 packs is the same to the byte, and the two mesh stages' packs did not change at all. On Vulkan
  the defaults and 13 presets, drawn with the old packs and the new ones, are the same pictures to the bit. Only the
  OpenGL, HLSL and MSL texts beside the SPIR-V are new.
- On OpenGL the defaults and all 11 presets that run there are drawn, and look like Vulkan's beside them but for the
  floor's Reflection Style, which only Vulkan has.
- Every other mode was asked the same: all eight that OpenGL has draw there, with their defaults and every preset that
  is not stepped over (68 pictures). Concrete Rain is Vulkan's alone by its registry entry.

**The guard, `tests/test_modes_link_on_opengl.py`.** Every program of every mode OpenGL has, at the mode's default
settings, is linked by the driver itself: the core's OpenGL warmer takes the pairs in a child process, without a window
or a picture. Beside it the baked texts of all packs are read: no vertex and fragment stage of one mode may number two
different blocks alike, whatever variant pairs them. With the packs of 22 December both fail and name `cloth_mirror`.
Bubble's dust and the Oscilloscope's beam and graticule still have unnamed blocks; their numbers stand apart, and the
check speaks up at the bake that brings them together.
