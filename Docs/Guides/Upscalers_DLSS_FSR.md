# DLSS and FSR in the native core

[Return to the live plan](../../Current_Plan.md) · Owner of the upscalers.

## Summary

Render Method on a mode's 3D Quality card is Native, DLSS or FSR, both at Quality. The operator ordered (19 Dec 2026)
the current NVIDIA DLSS and the current AMD FSR as optional methods for the modes, or parts of modes, where they lose
least, never FSR alone on this RTX 4090, proven with no ghosting and minimal loss. A mode offers the row only where it
nets a gain at a native-like picture: Extruded Bubble and Concrete Rain. There is no Auto on this row (operator, 19 Dec;
the 3D Quality tier and feature rows keep theirs: "We can leave Auto with the current visual design improvements").
Placement figures and how the steps were built:
[history](../Historical_Work/Upscalers_Placement_And_Build.md).

## Index

- [Current versions](#current-versions)
- [Break-even with the light model](#break-even-with-the-light-model)
- [A mode taking the whole-scene upscale](#a-mode-taking-the-whole-scene-upscale)
- [What the core's step does](#what-the-cores-step-does)
- [A scene drawn once and kept: Concrete Rain](#a-scene-drawn-once-and-kept-concrete-rain)
- [What the upscalers are told of motion (22 Dec)](#what-the-upscalers-are-told-of-motion-22-dec)
- [DLSS's models](#dlsss-models)
- [Linux: FSR built from AMD's source](#linux-fsr-built-from-amds-source)
- [Proof](#proof)

## Current versions

- **DLSS** 310.9.16 (`NVIDIA/DLSS` tag `v310.9.16`), driven through NGX on Vulkan directly, no Streamline. NVIDIA's
  proprietary SDK: its headers and libraries never enter the repository (the SDK may never be made subject to an
  open-source licence; SRPSS is MIT). The GitHub native build fetches the tag and links the NGX loader; the frozen build
  ships NVIDIA's runtime (`nvngx_dlss.dll`, `libnvidia-ngx-dlss.so` on Linux) under NVIDIA's terms with its notice.
  DLSS 5 runs on RTX 50 only.
- **FSR** SDK 2.4.0 (`GPUOpen-LibrariesAndSDKs/FidelityFX-SDK` tag `v2.4.0`, MIT): FSR 3.1.6 is what an NVIDIA GPU runs
  (the machine-learning FSR 4 runs on AMD RDNA 4 only). Windows loads AMD's signed DLLs; Linux builds the source.
- Local copies of both SDKs: `F:\Programming\Portable Installs\DLSS_SDK\310.9.16` and `FSR_SDK\2.4.0`. Acquire from
  the official pages (operator's authorisation).
- **Shipping.** `tools/native_sdk_fetch.py` (`fetch_upscalers`, pinned by sha256) puts the files in the SDK cache.
  `tools/build_layout.ps1` ships every DLL the module's manifest lists, `tools/linux_build.py` every file it lists,
  `frozen_build_audit.py` holds each build copy to the staged one, and `third_party_notices.py` names both libraries
  with their licences and refuses a runtime without one. `tools/upscaler_facts.py --module-dir <build>/rendering/native`
  asks a built product what it offers.
- **The NGX bridge** (`native/core/ngx_bridge`, `srpss_ngx.dll` / `libsrpss_ngx.so`): NGX's libraries use the C++
  standard library and the core imports nothing from msvcp140, so the bridge links NGX with a static runtime and
  exposes C functions only; the core loads it from its own folder (`native/core/src/upscalers.cpp`).

## Break-even with the light model

A layer pays where its cost at 4K times (1 - scale^2) exceeds what the upscaler's step costs. With the light model DLSS
draws with ([DLSS's models](#dlsss-models)) the step takes .42 ms alone and .44 to .51 in whole frames, so a layer pays
from about .76 ms of scaled work; the motion pass and the lift add .15 to .2 ms, so a mode wants to save .6 to .7 ms
before it gains. Judge by the measured saving, not the estimate. (With the transformer at .93 ms the threshold was
1.67 ms, and FSR's step costs .51.)

Each step's own GPU time at a 3840x2160 output on the RTX 4090 (synthetic inputs, `upscaler_facts.py --benchmark`):

| Method (ms) | DLAA / Native AA | Quality | Balanced | Performance | Ultra Performance |
| --- | --- | --- | --- | --- | --- |
| DLSS, library's default models | .95 | .93 | .93 | 1.24 | 1.03 |
| FSR 3.1.6 | .70 | .51 | .48 | .44 | .39 |

Render sizes: DLSS Quality 2560x1440, Balanced 2227x1253, Performance 1920x1080, Ultra Performance 1280x720; FSR
Balanced 2258x1270, the others as DLSS. Making a feature costs DLSS 26-76 ms and FSR 13 ms (about 900 ms for FFX's
first context, the runtime's load), once per size a card settles at.

What two thirds would save in other modes at 4K, before that cost (the card held at its clocks,
`scene_load/20261227_all_presets_awake/more.jsonl`): Rain Slick 1.69 ms of 4.19, Spire Garden 1.36 of 2.85, Crescent Gap
1.26 of 2.84, Bead Me Up .90 of 2.71, Night Drive .80 of 3.36. So at best Rain Slick goes from 38 to about 29 % of the
card and Neon Lake's heaviest from 26 to about 20; Waveform's others gain next to nothing. Bubble, Sphere and Extruded
Spectrum lose (they save .21 ms or less). Extruded Bubble's per-layer upscale was rejected: only the whole scene before
its post passes saves several ms.

DLSS and FSR for Neon Lake and Rain Slick is open in [Performance](../Tasks/Performance.md): after Waveform's exact
cuts, which may take that gain away. Each needs true motion of all it draws (ribbons, stones, rain, reflections), as the
ice did, and is judged in motion first.

Timing them against each other: draw the forms in turn in short rounds of one process, take each round's own difference
from Native and the middle of those. Another load on the machine then falls on all of them alike. Drop a single round
that stands out and say how many were dropped, never the run.

## A mode taking the whole-scene upscale

DLSS is not Extruded Bubble's alone (operator, 19 Dec: more modes are coming; Concrete Rain took it). The
core's upscale step is a mode program's, any mode's (`UpscaleStep`, ABI 70 on); what a mode does to take it is what
Extruded Bubble's P1-P2.3 found:

1. **Split the frame.** Only what moves with the camera goes through DLSS: the opaque scene drawn into a scaled target
   (`ModeTarget(..., scale=SCALE)`). What moves on its own (particles, glass, anything blended or with its own motion)
   draws after the step on the card target at its full size, as it draws without the upscale: DLSS's current models
   ignore the bias mask (P2.3), so through DLSS it loses its grain and ghosts.
2. **The card's depth.** If the parts after the step test depth, the step's full-screen lift writes the card's depth
   from the scaled scene's nearest texel at the pixel's jittered place (`u_upscale_jitter`, every pass of an upscaled
   program).
3. **Jitter.** List every scaled program's projection and lens-shift floats in the step's `jitter` (the members' signs
   by the rule in `jitter_members`); passes on the card get none.
4. **Motion.** A full-screen pass reprojects the scene's depth with the pose's `prev_` members (render pixels, x right,
   y down), as `eb_motion`. Never list a `prev_` member in the step's `jitter`. What bends or moves by itself in the
   scaled scene draws its own motion over that, by running its own vertex text with this frame's values and the last
   one's (`extruded_bubble_motion`), or its edges come out as teeth. What changes shape where it is (water, rays) has
   no motion to give: it is said to come from outside the frame, except within three pixels of anything solid.
5. **Values.** A program on the card takes the card's pixel values, one drawn scaled the scaled scene's
   (`extruded_bubble_values`' `card_*`); a pass of a scaled program that draws on the card is given its own by
   `member@pass`.
6. **Proof and placement.** A fresh take with the feature on (a take's settings are computed at capture), PSNR and 3x/6x
   crops against native, the cost under the operator's load ([measuring](Visualizer_Proofs.md#7-smoothness-and-cost));
   the feature stays per mode (`scene3d_<mode>_upscale`) and is offered only where it nets a gain at native-like
   quality.
7. **Quality.** DLSS Quality unless the mode measures Balanced worth it (the step's `quality`, ABI 75; the scaled target
   at 4/7, scales being n/d with d at most 8, and the lift's pack compiled at that scale: its `content_rule` bakes the
   scale in). Balanced pays only where the scaled scene's own work is heavy: DLSS's evaluate and everything after the
   step are the card's size either way.

## What the core's step does

- **The step** is one `SceneUpscale` with two backends (`"upscale": "dlss" | "fsr"`,
  `native/core/src/scene_upscale.cpp`, `rendering/native/mode.py` `UpscaleStep`): colour, depth, motion vectors in
  render pixels, Halton (2, 3) jitter, one phase a drawn frame, auto-exposure on HDR colour, reset on a cut. A target's
  `"scale": [n, d]` draws a surface-sized target at that share of the card; it is allocated at its exact size, and an
  input of any other size is refused and its frame lifted bilinearly instead (never a frame without a scene).
- **Availability** is the graphics ability `dlss` or `fsr`: NGX's requirements and FFX's loader, asked for the graphics
  card on the core's probe thread from the device's start (`upscale_availability`), never on the GUI thread; not NVIDIA
  is unavailable at once. Where the run lacks it the choice shows disabled with the reason and draws Native.
  Where the driver lacks one of NGX's device extensions, DLSS is unavailable and says which: NGX judges the card alone,
  answers yes and then refuses every feature (Debian under WSL2). The extensions are asked once a graphics card, on a
  thread of its own (NGX loads itself to answer, about .6 s).
- **Initialisation off the frame.** NGX and FFX start on their own threads at the first activation that draws an
  upscaled method or the first edit that turns one on (`bootstrap.prepare_upscalers`); until ready the card is lifted,
  unjittered, and the method's history starts at its first frame. `bootstrap.report_upscalers` logs how each start
  settled and takes a failed method out of the run's abilities, so a mode never stays at the lift. The take tools set
  `upscale_wait_ready`.
- **A resize** ([R-315](../Historical_Bugs/R-315_Every_Step_Of_A_Resize_Made_A_New_Upscaler_Feature.md)): a card whose
  size changes is lifted until it has kept its size for 250 ms, then one feature is made; the method takes over in a
  fade of 12 records, after its own start too. A size the method refuses is lifted and asked for once. A paused card
  records by itself until its picture is whole.
- **Beside a device's making.** NVIDIA's driver can stand still for good where NGX starts on one device while another is
  made, so a device's making and end never run beside NGX's start, questions, features and end (`UpscaleDriverScope`,
  `upscalers.h`; a lock of its own, taken before NGX's). No window waits for NGX's first two seconds: neither a start
  nor the probe begins before the GUI thread is back in its event loop. The driver lets no frame through while it makes
  a device (about 130 ms) or ends one (75), with Native as with DLSS. Proof:
  `native/core/python/device_start_check.py`; the stacks of the one hang:
  `.artifacts/evidence/native_core/driver_hang/20261226_ngx_beside_device_creation`.

## A scene drawn once and kept: Concrete Rain

The second taker of the whole-scene upscale (`concrete_rain_program.py`, `concrete_rain_values.py`). What it adds to
the rules above:

- **A full-screen pass can be the scaled scene.** Its fragment writes `gl_FragDepth` for the lift, in a pack of its own
  (`small.frag`): the core refuses a depth write into a target without depth, so Native's pack writes none.
- **What a blended thing shows is handed on.** Rain bends the street behind it, which a pass after the step no longer
  has in the right place, so the scaled pass writes the bent street as a second image.
- **Glinting water keeps no history**, as Canopy Cut's does not, but its margin round edges is seven pixels. FSR takes
  the motion of what lies beside a pixel for its own, and three left dotted lines along joints.
- **Where there is no history, enlarge it yourself.** There an upscaler has one small picture and its own filter: FSR
  turns a glint of one bright pixel into a round bead, DLSS into a dim one. `open.frag` lays that part of the small
  picture over the result, cubic, in the values it will be seen in, never past the four pixels round it: .1 ms at 4K.
  Its mask must have no holes: small stones counted as edges left single pixels of the upscaler's between ours.
- **Give FSR numbers it can hold.** Glints above what half floats hold came back as pixels that are no number, black
  specks that a blend keeps. The small picture is capped at 60 and never below 0.
- **It pays from about 3 ms of scaled work at 4K**: the water falls from 2.96 to 1.37 ms, the step costs 1.08 (DLSS) or
  .66 (FSR): .3 ms less in all under DLSS and .7 under FSR. At 1440p it is nearly even.

## What the upscalers are told of motion (22 Dec)

Rules that hold for every scene and both methods; each was once broken and smeared or notched a picture:

- **A `prev_` member never takes this frame's jitter** (`jitter_members()`), or every motion vector moves with the
  jitter and no history settles.
- **The jitter sign is (1, 1) for FSR as for DLSS.** A sign fitted while last frame's projection was jittered hides the
  fault.
- **What moves by itself draws its own motion** over the camera's: kelp leaves and stems (`kelp_move_leaf`,
  `kelp_move_stem`), the ice floes and lumps (`eb_motion_floes`, `ice_lumps_move`, `extruded_bubble_motion.py`). A
  swaying leaf that is told to neither stands still for them.
- **Every input is read from its image's first row.** DLSS drew notched stalks from a base row that was not 0 (every 4K
  display); the core allocates a scaled target at its exact size.
- **A pattern a scene pass sizes in pixels takes the card's**, never the frame it is drawn into (Canopy Cut's embers
  were coarser under an upscaler).
- **A step that measures in pixels inside the smaller picture takes the smaller picture's pixel** (the water's bend
  behind a lump of ice reached too far with the card's).
- **Open water keeps no history** (it streaks); beside anything solid it does, or thin stalks come out notched though
  the PSNR rises. Judge an upscaler's edges by eye as well as by number.
- **Concrete Rain** is told the view's own motion. Its water keeps no history on purpose and leaves, splashes and
  falling rain are drawn after the step; the grate's steam, the wall trickles and the lamps' sparks have the view's
  motion only and show no trail.

Left open and accepted: under DLSS a mark one or two pixels wide on a stalk's edge here and there (Extruded Bubble
preset 9), where a far leaf in the haze drifts against a stalk by hundredths of a pixel; FSR has none. Before and after
figures and the tools (`upscale_proof.py`):
`.artifacts/evidence/visualizers/extruded_bubble/canopy_cut/20261222_fourth_stage/`.

## DLSS's models

DLSS draws with **E**, the light model of the generation before the transformers, in every mode that offers DLSS. There
is no row for it: `DLSS_MODEL` in `rendering/native/mode.py` names it, and `UpscaleStep.model` lets a tool name another
(an empty name is the library's own choice). The letters are NVIDIA's.

- **The fallback.** The core sets NVIDIA's hint before it makes the feature (ABI 97). NVIDIA marks E and F deprecated; a
  library that no longer has the model asked for draws with its own choice, and nothing is refused. `upscale_state()`
  says which was asked for and which runs, and the log says it once a run, as a warning where the two differ.
- **What each costs** (the step alone, 4K, Quality, RTX 4090): E .42 ms, F .42, J .93, K .94 (the library's own choice);
  FSR .51. NVIDIA's guide gives about 198 MB at 4K for E and F and 307 for J and K. Whole frames:
  [Performance](../Tasks/Performance.md#upscalers-that-do-not-save).
- **Why E.** Judged beside Native at 3840x2160 in six scenes, at rest, on the orbit at Auto Rotate's pace, in a quick
  drag and as it stops. No ghosting and no bending of posts, kerbs, cables or stalks. Its edges in motion are as smooth
  as Native's or smoother. F costs the same, is softer everywhere and drew a doubled line at the picture's edge once.

  | Mean distance to Native, orbit and quick drag | K | E | F |
  | --- | --- | --- | --- |
  | Kelp | 1.08, 1.30 | .94, 1.01 | .95, 1.01 |
  | Canopy Cut | 1.69, 2.04 | 1.48, 1.53 | 1.55, 1.56 |
  | Ice Passage | .73, 1.03 | .61, .72 | .60, .71 |
  | Rain, corner | 1.52, 1.44 | 1.46, 1.34 | 1.48, 1.36 |
  | Rain, alley | 1.90, 1.90 | 1.88, 1.89 | 1.90, 1.90 |

  Without kelp all three lie at .17 to .20.
- **Why no choice.** The transformer K was better in no scene. In a quick drag it draws stepped outlines into the open
  water beside stalks, frays a far ridge's edge and puts blocks into the light shafts at the picture's edge. It costs
  twice as much, and is slower than Native in both streets and in the Bubble without kelp.
- **What is worse than Native under every model alike:** the finest detail. Glitter on wet stone and rock is drawn as
  small strokes instead of sharp points, the finest veins in ice and the grain of rock are softer, and a stalk may show
  a small notch at its side.

- **What the validation layer says** (27 Dec, `native/core/python/upscale_layer_check.py`: Concrete Rain and Extruded
  Bubble's ice, each method in a process of its own). Nothing of ours under Native, FSR or the transformer. Under E
  NVIDIA's library clears an image of its own (`nv.ngx.dlss.resource`) without waiting for the barrier it gave just
  before (SYNC-HAZARD-WRITE-AFTER-WRITE); under K it does not. Both commands are NVIDIA's, so there is nothing for us to
  mend, and no wrong pixel was seen. The layer sees it in two places, as the library records it and at Qt's submit where
  the barrier came a frame earlier; `vk_validation.py` excuses both, and only where image and commands are NVIDIA's. It
  uses up that id's ten messages, so the check draws the transformer too, whose barriers of ours are the same. Under FSR
  one warning is AMD's own: its shader names the motion image Rg32f while its library makes it R16G16.
- **A newer library** may no longer have E and F, which NVIDIA marks deprecated. NVIDIA also keeps a copy of the library
  on the user's PC (`%ProgramData%\NVIDIA\NGX\models`) and can renew it by itself. An app asks for that with
  `NVSDK_NGX_UpdateFeature`, which we do not call, and a title that names its model keeps it (NVIDIA's programming guide
  310.9.16, 2.4 and 3.12.1). Should another copy ever run all the same and lack E, the fallback above and its warning in
  the log apply.

Sheets and figures: `.artifacts/evidence/performance/upscalers/20261227_dlss_models/`.

## Linux: FSR built from AMD's source

Windows loads AMD's signed `amd_fidelityfx_loader_vk.dll` and `amd_fidelityfx_upscaler_vk.dll`; Linux builds the same
FFX API from AMD's FidelityFX SDK v2.4.0 source into one `libamd_fidelityfx_loader_vk.so` (the loader and the FSR 3.1.6
upscaler), staged beside the module with FSR's licence, and the core `dlopen`s it from its own folder, with the same FFX
calls as Windows. Linux ships DLSS's runtime too.

- `tools/native_sdk_fetch.py` pins the SDK source and HLSL files (Linux only; the four API headers and licence are
  shared). `tools/ffx_shader_permutations.py` fetches Microsoft's DXC v1.10.2611 (pinned), compiles the ten passes' 64
  option values in AMD's arguments (1280 compiles, about 30 s), keeps identical SPIR-V once, reflects each module and
  writes the headers `ffx_fsr3upscaler_shaderblobs.cpp` includes (160 distinct modules). `native/core/ffx_loader` builds
  the library (C++20, hidden visibility, the five FFX entry points its only exports, static libstdc++); CMake adds it on
  Linux where the sources are, which defines `SRPSS_HAS_FSR`. The Linux workflow runs the generator after the SDK fetch
  (its cache key covers it) and installs `libvulkan-dev`. DXC's Linux release needs glibc 2.38, so the workflow runs the
  generator in Python's Debian 13 image pinned by digest (the 22.04 job's glibc 2.35 stays the module's floor).
- It matches AMD's own Vulkan blobs, read from the signed DLL: SPIR-V 1.3, no 16-bit type in any FSR 3 module, SRVs from
  binding 0, UAVs from 128, constant buffers from 256, samplers from 320, resource names and formats equal.
  Keep AMD's 32-bit tables: true 16-bit SPIR-V passed DXC's validator and dozen refused its accumulate pipeline.
- What the published source omits is supplied without editing AMD's files (`native/core/ffx_loader`): the driver-side
  provider `ffxProviderExternal`, the provider list, miniz, `git_hash_branch.h`, the MSVC string functions and `ui64`
  suffix, and the opaque context storage doubled (sized for Windows' 2-byte `wchar_t`; AMD's static assert refused it).
  FSR 2.3.4 is not built on Linux (the core never asks for it), so `upscaler_facts`' version list differs from Windows'.
- Proof: `scripts/linux/ffx_loader_smoke.sh` in Debian (built in 13 s, `ffxQuery` gives 3.1.6, a 1440p to 4K context is
  made and destroyed); the GitHub Linux module draws Extruded Bubble with Kelp hidden on Vulkan with no native fault.

## Proof

Off is identical to Native (the stores). On: no ghosting (a beat-flash and fast-camera window at 3x, frame by frame),
minimal loss (3x sheets against Native over the operator's wallpapers), GPU time at 4K (`gpu_frame`, per pass). Under an
upscaler two starts of one tree are not equal: draw each side several times
([the proof guide](Visualizer_Proofs.md)).
