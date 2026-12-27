# Attribute Vulkan frame cost and remove redundant work

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for the step 8 optimisation plan: attributing Vulkan frame cost and removing redundant work
without touching the Visualizer's cadence, refresh, vsync or pacer. It covers shared runtime and mode switching, Vulkan
path attribution, the broad per-frame fault, quality controls (3D Quality architecture and granular user controls, VRS
last), and per-mode items for Neon Lake and Extruded Bubble. Waveform performance is recorded as closed.
Fidelity-preserving exact cuts come first and lossy levers last.

## Index

  - [Step 8: optimisation plan (the 4K survey of 29 Nov)](#step-8-optimisation-plan-the-4k-survey-of-29-nov)
- [Upscalers that do not save](#upscalers-that-do-not-save)
- [8.W Waveform reference](#8w-waveform-reference)
- [Shared runtime and mode switching](#shared-runtime-and-mode-switching)
- [8.V Vulkan path](#8v-vulkan-path)
- [8.0 Shared per-frame work](#80-shared-per-frame-work)
- [Conditional and side investigations](#conditional-and-side-investigations)
- [8.10 Quality controls](#810-quality-controls)
- [8.3 Neon Lake](#83-neon-lake)
- [8.4 Extruded Bubble](#84-extruded-bubble)
- [Proof and conditional quality work](#proof-and-conditional-quality-work)

#### Step 8: optimisation plan (the 4K survey of 29 Nov)

Context

- **Off limits (core rule; operator, 29 Nov: "do not fuck with refresh rate or visualizer cadence"):** the Visualizer's
  90 Hz logical cadence, its publication and wake, the swap interval, vsync and the Quick pacer (`Spec.md` "Do not
  improve counters by reducing authored cadence"; `Performance_Optimization_Contract.md` "Quick presentation
  authority"). The cost is cut per frame, never by drawing fewer frames. The window presents `Composed: Copy with GPU
  GDI` (DWM composes Display 1): presentation is a fact only.
- The hole is architectural (operator, 29 Nov: "a huge architectural hole/leak in our performance"): each heavy mode
  draws its whole scene at full 4K at a cost a 4090 should not need. Survey: `.artifacts/evidence/native_core/
  gpu_4k_survey/20261129_survey/`; each box below carries its own latest figure.
- Current baselines at 4K expanded, D1 idle (lead, 7 Dec; `display/d1_run/20261207_w8b_*`): Neon Lake's surface
  3.78 ms, Waveform's 3.53 ms; outside the surface about 0.35 ms (the present copy, the job thread). Judge by
  `gpu_frame`, `surface` and PresentMon's `GPUBusy` with the clock (Task Manager reads utilisation at the current
  clock; Tooling.md 4.1), never the engine counter alone.
- Idle is the best case (operator, 7 Dec: "this is only without any load which is unrealistic for most users"): a draw
  rate under a game's load is measured with `--load game60`.
- Fidelity (operator, 7 Dec: "everything eventually gets addressed and ideally with no fidelity loss. Fidelity uplifts
  are accepted if they ever happen"): exact cuts first; a lossy one only when no exact cut is left and with stills to
  the operator. Gates for every box: the touched layers' pixels before against after (never stored) and layer L against
  its store, unchanged; GPU ms, GPU %, clock and fps before and after on D1, under whatever load runs. The full
  reactivity check runs once per mode, after all its optimisations pass (operator, 29 Nov: fast checks, never several 60
  s songs redrawn pixel by pixel).
- Reactivity references: `Docs/Guides/Fast_Reactivity_Baselines.md` (1.1 and 9.2). Sphere stays unprotected until its
  [proof](NativeModes.md#sphere-proof) is made.
- The other step 8 items stay in their boxes: the Vulkan path's CPU cost (Performance), the Studio's screen-sized hidden
  host, the json and per-key settings residuals.

## Upscalers that do not save

- [~] **DLSS and FSR both make Extruded Bubble and Concrete Rain lighter than Native in all seven moments measured** (27
  Dec). What did it: the exact cuts below, and DLSS drawing with its light model, whose step takes .42 ms at 4K where
  the transformer's takes .94. Whole frame at 3840x2160, one held moment each, VRS on, the four forms drawn in turn in
  one process, the mean of the least one in fifty drawings:

  | Moment | Native | DLSS, transformer | DLSS, light (as built) | FSR | Light against Native |
  | --- | --- | --- | --- | --- | --- |
  | Rain, corner | 3.41 ms | 3.46 ms | 2.92 ms | 3.03 ms | -.49 ms |
  | Rain, alley | 2.92 ms | 3.27 ms | 2.73 ms | 2.87 ms | -.20 ms |
  | Bubble, no kelp | 2.29 ms | 2.77 ms | 2.22 ms | 2.25 ms | -.08 ms |
  | Bubble, kelp | 3.30 ms | 2.82 ms | 2.31 ms | 2.47 ms | -.99 ms |
  | Bubble, kelp, a large bubble close by | 3.66 ms | 3.19 ms | 2.68 ms | 2.85 ms | -.98 ms |
  | Bubble, Ice Passage | 5.02 ms | 4.34 ms | 3.79 ms | 3.89 ms | -1.23 ms |
  | Bubble, Canopy Cut | 4.25 ms | 3.10 ms | 2.56 ms | 2.69 ms | -1.69 ms |

  Without kelp the saving is small. A second run of Ice Passage agreed to .01 ms; Canopy Cut's
  first run was spoiled by another load and is not used.

  **The rule for what an upscaler can save:** at Quality the smaller picture spares about 5/9 of what is drawn small, so
  a layer pays from about 1.7 ms with the transformer (.94 ms a step) and from about .76 ms with the light model (.42).
  Kelp and Canopy Cut spare more than that, because a small picture also drops Native's second sample.

  **The first table that stood here is withdrawn** (3.4 to 8.3 ms, DLSS slower everywhere). Its Concrete Rain rows set
  VRS on against VRS off. Its Extruded Bubble rows are about twice what this method finds; why is not known. One
  difference: `mode_load.py` takes the median of three seconds of a song and scales it by a clock read every .3 s.
  - [x] **VRS reaches Concrete Rain in the product, under Native, DLSS and FSR alike** (26 Dec, in main). Every mode
        that offers a quality feature is tested to follow it, also while it is drawing. Whole frame at 3840x2160, preset
        1, 420 drawings each, alone on the machine (`.artifacts/handover/upscale_cost/vrs_proof.py`):

    | Street | Native, VRS off, on | DLSS, off, on | FSR, off, on |
    | --- | --- | --- | --- |
    | Corner | 5.27, 3.13 ms | 4.14, 3.23 ms | 3.72, 2.81 ms |
    | Alley | 4.05, 2.40 ms | 3.58, 2.90 ms | 3.20, 2.52 ms |

    At real size the lead could not tell it from the full rate; at 3x the glitter is softer. Without VRS both upscalers
    save; with it only FSR does, and only at the corner.
  - [x] **Where the time goes, pass by pass** (26 Dec; whole frame at 3840x2160, preset 1, VRS on, every form in one
        process and drawn in turn, the mean of the least one in fifty):

    | Scene | Native | DLSS | FSR | DLSS's own step, FSR's | The smaller picture saves |
    | --- | --- | --- | --- | --- | --- |
    | Rain, corner | 3.13 ms | 3.24 ms | 2.81 ms | 1.03, .61 ms | 1.25 ms |
    | Rain, alley | 2.43 ms | 2.92 ms | 2.55 ms | 1.07, .69 ms | .90 ms |
    | Bubble, no kelp | 2.50 ms | 3.04 ms | 2.53 ms | .95, .44 ms | .65 ms |
    | Bubble, kelp | 3.78 ms | 3.69 ms | 3.30 ms | 1.01, .63 ms | 1.35 ms |

    **Why the transformer cannot win where Native is this cheap:** its own step takes .95 to 1.07 ms at 4K whatever the
    scene, and with VRS the smaller picture saves about as much or less. That step is NVIDIA's; we ask nothing extra of
    it (no exposure made for us, no sharpening, no masks). The rest it adds is ours and small: the motion .15 ms in the
    rain, the open water .07. FSR's step costs about half and mostly pays.
  - [~] **Three exact cuts, for every Render Method** (26 Dec). Before and now, measured as above, the card held by
        nothing else; the pictures are equal to the pixel in all four scenes under all three, at 3840x2160 and 1531x867:

    | Scene | Native | DLSS | FSR | Now against Native: DLSS, FSR |
    | --- | --- | --- | --- | --- |
    | Rain, corner | 3.34 to 3.20 ms | 3.47 to 3.22 ms | 3.06 to 2.79 ms | +.02, -.41 ms |
    | Rain, alley | 2.62 to 2.51 ms | 3.11 to 2.93 ms | 2.73 to 2.54 ms | +.42, +.03 ms |
    | Bubble, no kelp | 2.51 to 2.24 ms | 3.06 to 2.73 ms | 2.53 to 2.21 ms | +.49, -.03 ms |
    | Bubble, kelp | 3.78 to 3.49 ms | 3.69 to 3.19 ms | 3.30 to 2.80 ms | -.29, -.68 ms |

    - *Clears* (ABI 96): a target of one sample is cleared as its first pass begins, no longer by a draw over all of it.
      .09 to .14 ms under Native, .12 to .20 under an upscaler. Nothing is left uncleared, so no pass has to promise
      that it covers everything. Waveform, Oscilloscope, Bubble, Neon Lake's shafts and every mode's own surface go the
      same way.
    - *`lift`*, the small picture enlarged before an upscaler overwrote it, is gone from Concrete Rain (about .04 ms).
      What it still did, the picture's edge beyond the card where the glow reads, `open` does now.
    - *Extruded Bubble's near layer* is drawn and spread only while a body stands in it (`near_layer_holds`, in
      `extruded_bubble_values.py`): .18 ms under Native, .12 under an upscaler, for .05 to .07 ms of the processor. It
      is in the Bubble's rows above. Only whole glass with no Atmosphere and no frost has the layer, among the shipped
      presets Night Water; there it was empty in 59 to 74 % of the frames of three songs, for up to 17 seconds on end.
  - [ ] **Left alone, with their price:**
    - *The motion pass ended early where nothing moves:* .01 ms in the rain, .04 in the Bubble.
    - *A second sample under an upscaler:* there is none, and the edges are as smooth as Native's at 3x. Native's own
      second sample costs .45 ms with kelp and .30 without.
    - *Kelp edges under an upscaler:* there are none; drawn after it they cost .12 ms (DLSS) and .11 (FSR) and were no
      better at 3x.
    - *Only enlarged, no upscaler:* Bubble without kelp would take 2.03 ms.
    - Saying where the bodies end to the motion pass made it slower (+.03 ms).
  - [~] **Found with it and mended:** on a card of odd width Extruded Bubble's last column stayed dark wherever VRS
        shades in blocks of two, one pixel under Native and up to three under an upscaler (`conventions.py`,
        `srpssItemOnly`, by which Waveform's floor is drawn too). Held by `spared_work_check.py --rounds rates`.
  - [~] **DLSS draws with its light model, and there is no row to choose another** (operator, 26 Dec: "Non-transformer
        DLSS is much lighter on the system if less visually impressive at times"; Light is the default "unless you see
        ghosting or distortion on renders"). Built with ABI 97. Neither was seen under the light model E in six scenes
        at rest, on the orbit, in a quick drag and as it stops, and it stands nearer to Native than the transformer in
        four of them and as near in the other two. The transformer was better in no scene and is slower than Native in
        three, so a row would offer nothing. Which model, its fallback, the figures and what is worse in the picture:
        [DLSS's models](../Guides/Upscalers_DLSS_FSR.md#dlsss-models). In the System Load bars DLSS counts as a saving,
        as FSR does. Evidence: `.artifacts/evidence/performance/upscalers/20261227_dlss_models/`.
  - [~] **Found with it and mended:** Ice Passage's floes and lumps drifted without the upscalers being told, and the
        water behind a lump was bent by the card's pixel in the smaller picture ([the
        guide](../Guides/Upscalers_DLSS_FSR.md#what-the-upscalers-are-told-of-motion-22-dec)).
  - [ ] **A big bubble's glass near the eye (found 27 Dec; before the ceiling below).** In Night Water at 4K the step
        `shells` goes from 1.2 to 23 ms within 70 pictures of a loud passage, as the bass bubble grows to four fifths of
        the picture's height; all other steps together stay at 5 to 6 (beside a game, so the times hold against each
        other only). So Extruded Bubble is dearest exactly when the music hits: read with the card awake, 20 % of it
        before the bass and 71 with it, and 68 with DLSS or FSR, as the glass is drawn after them at the card's size. No
        other preset comes near that. First find what a glass pixel pays for: the parts of the shader this preset has
        off, the back wall and the front one, the pixels of the quad round the circle, whether the coarse rate reaches
        it. The picture stays the same to the bit; the bubble's size and its answer to the music are not touched. Its
        condition (operator, 27 Dec): "It better examine every bubble in night water and kelp when it does, especially
        that it does not degrade them when they line up against the surface of the water behind them." So every bubble
        is compared by itself before and after, those before the surface counted, and the lead compares other moments
        with a script of their own before the merge. Evidence and the script that times the step:
        `.artifacts/evidence/performance/scene_load/20261227_night_water_glass/`.
  - [ ] **Concrete Rain's water for less, with the same picture to the bit (lead, 27 Dec; with the builder of the cores,
        after Waveform).** The water is 80 % of the corner's cost and 73 % of the alley's; all the rest of the finished
        street is under 1 ms (`.artifacts/evidence/performance/concrete_rain_passes/20261227_now/times.txt`, the shares;
        the times were read with the card's memory asleep). First find what a pixel of it pays for: take one part of
        `concrete_water.py` out at a time and time the pass (rain rings, the hits' rings, the music's waves, the run at
        the kerb, the lamps' halos, mist and steam, the soft edges). Then spare a pixel what comes out as nothing there:
        a part whose share is 0 for dry stone, for the far road or for a street without that thing need not be worked
        out. No part gets coarser and none answers the music less. Proof: the street's eleven pixel keys
        (`tools/visualizer_replay/pixel_keys.py check`), and moments of the lead's own.
  - [~] **Ice Passage takes 39 % of the card for 46, the same picture to the bit (27 Dec).** What hung on no size (the
        rest shrinks as it should): the floes' bodies, dearest of all, 1.05 ms of `ice_masses`' 2.65 at 4K, .58 at
        1080p, .31 at 960x540; the dust behind the lumps .20 at any size, the bubbles' small mirror of the scene .16 and
        its faces .10, the lumps' bodies about .10, the bubbles' trails .05. **Built:** a corner of a floe worked out
        how far the floe's rim lies five times, the dearest thing in it; now a patch finds it once for each line from
        the middle to the rim (33 times, not 605), and a patch that lies wholly beside the frame ends before its
        corners. `ice_masses` 2.65 to 1.87 ms at 4K, 1.10 to .66 at 1080p, .49 to .27 at 960x540. The whole picture at
        4K: 5.07 to 4.37 ms, under DLSS 3.86 to 3.20, under FSR 3.94 to 3.24; at 1080p 20 to 17 % of the card. 210
        pictures of half a minute at 4K and 1080p, and 400 on end under DLSS and under FSR: no pixel apart. (A way
        round, as cosine and sine, must not be handed from one part of a mesh stage to the next: that alone moved
        corners by their last bit and 160 pixels with them.) The dearest step now is the light shafts', 1.92 ms at 4K
        (scaled to 2.5 GHz, as the steps' figures here are); it shrinks with the size. *The lead's own look:* 166
        pictures in six songs, more and larger floes, ice in Night Water and Kelp Cathedral, an eye close under the ice,
        and 60 more from ten views to the sides, behind and up into the floes: the same to the bit
        (`.artifacts/evidence/visualizers/extruded_bubble/ice/20261227_lead_check_rims/`). Not yet run in the real app.
        (In these drawings `auto_rotate` does not turn the camera; a view is set by `turn`, `tilt`, the lens and the
        eye's place.)

        **Tried and not built:**

    - *The ceiling drawn depth first:* 4 % of its shaded pixels lie under a nearer floe. The first run costs .50 ms and
      saves .06, and the picture would change, for a hidden floe's glow adds to the picture today. What is shaded more
      than once are pixels on the triangles' edges: 3.24 million for 2.08 million of ice.
    - *Noises left out where they weigh nothing:* 2 % of the step, and a few pixels one level apart.
    - *Proposal, not to the bit: the lumps' dust by a mesh stage,* each grain worked out once and not once a corner:
      .17 ms less at every size, 3 % of the picture's time at 4K and 13 % at 960x540. The grains stand where they stood
      but for the last bit; .03 % of the pixels differ, single points of dust by up to 50 levels, and 3x cut-outs side
      by side show no difference. The patch and the pictures: `.artifacts/evidence/performance/glass/20261227_ice/`.
    - *A coarser net for the largest floes, not advised:* 42 by 8 patches for 60 by 12 saves .2 ms, half as many .54,
      and both draw the outlines and the veins otherwise.
  - [ ] Waveform and Neon Lake have no upscaler. Their heaviest looks came out about even; they have grown, and Rain
        Slick and Neon Lake's heaviest would gain now ([the
        figures](../Guides/Upscalers_DLSS_FSR.md#break-even-with-the-light-model)). After Waveform's exact cuts.
  - [x] Settings' words on Render Method say what it does and promise no speed (26 Dec).

## 8.W Waveform reference

- [~] **Rain Slick keeps its rate at 4K: 89 pictures a second, 49 before (27 Dec).** The cause was neither the card nor
      its clock but the interface's thread
      ([R-320](../Historical_Bugs/R-320_The_Interfaces_Thread_Had_No_Turn_Left_For_Rain_Slicks_Pictures.md)): between a
      picture's arrival and Qt's request for a frame it worked 7.9 ms (median; up to 10.8 on a busy PC), so the next
      picture came before Qt had its turn, and two of them got one frame. 5 ms of it searched the ground's tiles for the
      stones, in every picture anew though the camera held; no other preset has stones. The rest was Waveform's record.
      Both are mended, every value the same to the bit, and the rate, vsync and the pacer untouched.

      | 4K, the real app, by turns in one hour | Pictures a second | Card (at 90 a second) | One processor thread | Thread's work a picture |
      | --- | --- | --- | --- | --- |
      | Rain Slick, as it was | 43 | 38 % | 153 % | 9.7 ms |
      | Rain Slick, now | 89 | 35 % | 71 % | 1.8 ms |
      | Preset 1, as it was | 87 | 28 % | 90 % | 3.0 ms |
      | Preset 1, now | 88 | 25 % | 75 % | 1.8 ms |

      The picture is the same, so the small differences in the card's share are the runs' own. The 52.6 pictures of
      Preset 1 on 29 Nov came before the stones, so these were not their cause; what was is not known, and they do not
      come back today.
      Evidence: `.artifacts/evidence/performance/scene_load/20261227_slick_*/`.
- [~] **Waveform's picture costs the card a tenth to a quarter less, the same to the bit (27 Dec).** All twelve presets
      at 4K, High, Native with VRS, the card held at 2775 MHz and its memory at 10501, the same tool before and after:

      | Preset | Before | Now | Share of the card, before | Now |
      | --- | --- | --- | --- | --- |
      | 12 Rain Slick | 4.19 ms | 3.83 ms | 38 % | 35 % |
      | 1 Night Drive | 3.36 | 3.03 | 30 | 27 |
      | 2 Silk Bands | 3.27 | 2.41 | 29 | 22 |
      | 8 Bead Me Up | 2.71 | 2.13 | 24 | 19 |
      | 11 Aurora Lake | 2.70 | 2.06 | 24 | 19 |
      | 3 Teal and Ember | 2.26 | 1.75 | 20 | 16 |
      | 10 Complete Scene | 1.89 | 1.46 | 17 | 13 |
      | 6 Sunset Swell | 1.86 | 1.54 | 17 | 14 |
      | 5 Deep Sea Gold | 1.76 | 1.44 | 16 | 13 |
      | 7 Neon Tide | 1.69 | 1.33 | 15 | 12 |
      | 4 Violet Ice | 1.60 | 1.28 | 14 | 12 |
      | 9 Shadow Theatre | 1.55 | 1.39 | 14 | 12 |

      What was cut: the floor reads its fog once instead of twice, and no relief, grain or mirror that cannot show; its
      first pass keeps what it reads of the maps while the camera holds (a second kept target by the floor cache's key,
      25 MB at 4K); sheets that are all cloth give their bloom with their paint and are no longer drawn a second time
      for it (`light_draws`); a yielding floor asks how far its dents reach (`give_reach`) and searches for its surface
      only there. *Proof:* 984 pictures from fourteen settings (the presets and the frozen ones) and loud inputs, at 4K
      and 2563 by 1447, with VRS, without it and at Quality Low: every sum the same; and 240 more of what no preset asks
      of the floor together, a moving camera and the key light's shadow over puddles, mirror and yielding ground. The
      three larger cuts, broken on purpose, each moved their pictures. The lead drew 294 more in other songs, with a
      yielding floor, half cloth and at card size, and 42 from seven turned, tilted and lifted cameras
      (`.artifacts/evidence/visualizers/waveform_ribbon/20261227_lead_check/`): the same to the bit. Not yet run in the
      real app. Evidence: `.artifacts/evidence/performance/scene_load/20261227_waveform_after/` and
      `.artifacts/evidence/visualizers/waveform_ribbon/exact_cuts/` (the kept sums, the tools, the kept stones as a
      patch).
  - **Not made, with their prices.** *The stones of Rain Slick's dry ground kept while the camera holds*: .25 ms,
        but one pixel in one of 24 pictures at the odd size moved by one step of 255 (the kept target has one sample a
        pixel, the scene several; likely where two of the floor's triangles meet, not proven), and 100 MB at 4K. *The
        many-sampled scene's clear and its second resolve*: .1 and up to .18 ms, tried on 15 Nov: .06 at best and not
        safe beside a resolve. *The scene's reload round the transparency run*: about .06. *Fixed instead of asked loops
        in the wide reads, and threads of hidden sheets*: .02 and .01, to the bit the same, not worth their code.
  - **What does not shrink with the picture,** by its design and not by a fault: the fog's two grids and the light
        field, .2 ms at every size, and the cloth's hidden sheets, .09 (they are drawn 720 rows high at most). Preset 12
        costs 3.83 ms at 4K and 1.43 at 1080p, where the floor works its reflections out on its own pixels.

Waveform performance was closed before that. What was done, measured and disproved:
`Docs/Historical_Work/Waveform_Performance_Investigation.md`.

Latest 4K expanded preset 1 game60 check (12 Dec, 670716100, hidden Display 1,
local evidence `visualizers/waveform_ribbon/live_check/20261212_current_p1_game60/summary.json`):
63.4 native swaps/s over 53.8 s, 90 logical updates/s, median/p90 gap 15.84/22.20 ms,
2.2% over 25 ms, zero hitches over 50 ms. GPU frame median 3.56 ms, surface 2.62 ms,
71% GPU at 2,775 MHz, 72.3% system CPU. Delivery still varies. The earlier 53.2 result
is historical. Separate runs do not establish the cause of the difference.

## Shared runtime and mode switching

- [ ] **A preset or mode click pays for what it changes (operator, 18 Dec: "This was supposed to be fixed ages ago. See
  to it we do it properly and architecturally robustly so we don't fall into this again").** The settings side is done:
  a click pays its own mode's keys, prepared before the click where it can be, and cost contracts hold it ([Settings
  architecture](../Architecture/Settings_Architecture.md); figures in its
  [record](../Historical_Work/Settings_Architecture_For_Growth.md) and R-308). Every mode's shader pack is read once per
  file version (`rendering/native/shader_packs.py`), and since 24 Dec every transition's. **Left: the render side's
  apply**, a 57-88 ms frame gap per click (`PERF_HUD` dt_max) and a 176 ms frame with no Python at the first one:
  attribute it in the core (the box below, "Attribute shared program changes on D1") and measure the mode click
  (double-click). The next click's preparation waits `_NEXT_CLICK_SETTLE_FRAMES` after an activation, because pure
  Python beside the apply holds the GIL against it. A hidden run shows a click's GUI stall in the stall log only, never
  in `PERF_HUD`.

  No lasting frame latency from a click (the operator's question, 19 Dec: what matters is latency going forward, not the
  switch): logical publish to presented swap, median 9.5 ms before the first click and 9.6-10.5 ms in each window
  between later clicks, frame intervals 11.05 ms throughout; the one higher window (13.8 ms) is an image transition
  running beside the Visualizer at that time, in the baseline run too
  (`.artifacts/evidence/settings/preset_click_cost/20261219/steady_latency.py`, `latency_stages.py`).

  The apply side, timed per call on the GUI thread (hidden D1, EB, `20261219_preset_click_timed*`, a temporary hook,
  never committed): the worker's commit reply 8-14 ms (`configure_presentation_side` 6.5-12 ms: the presentation reset
  to defaults and every control re-applied, 4.7 ms of it on a quiet thread), then the new activation's first `_sync` in
  the same frame: 13-34 ms, of which a preset step that changes the program variant (Extruded Bubble's Kelp, Atmosphere
  or scene samples; two clicks in four) pays `item.program` 20-32 ms (the Python description is 2 ms: the core's
  `ModeSource::setProgram` takes the mutex the render thread holds, or the program's conversion costs; attribute it
  inside the binding, the box "Attribute shared program changes on D1"), and an unchanged variant pays `item.settings`
  3-6 ms plus `item.bind` to the activation's new frame mapping 3.3-4.2 ms; then the completion 8.6-10.4 ms (the store
  write 6-7.7 ms). Next, by size: the variant change (keep the last variant's program, or build the next step's variant
  ahead, in the core), the reset and re-apply (only what the activation changes), the store write, the per-activation
  frame mapping (one per stream, not per activation). The per-frame route sync on the GUI thread is 1.5 ms median
  (encode 1.2 ms), outside the click. **The program change, cut (19 Dec, 18d5fbb6d):** the 20-32 ms was the core
  decompressing every shader pack (22-28 ms offline for Extruded Bubble's 60-81 packs, `mode_program_layout`), not the
  render thread's lock; each native item now keeps its last two programs' shaders by their bytes (`UnpackedShaders`,
  freed with the item). D1 (`20261219_preset_click_cached`): a stage combination seen before now costs the first frame
  7-13 ms; the first appearance of a combination is still cold (43 ms once). **Entering Arrange (19 Dec, D1 hidden, 6
  widgets, `20261219_arrange_entry_timed`):** 25-38 ms on the GUI thread (`bind_session` 13-23 ms: QML builds each
  widget's edit frame, 1.3-1.6 ms a frame offline with no block of the delegate dominating; the scene's bind 5-11 ms),
  the first entry of a run 116 + 43 ms of frame gaps (QML's first build); a save 22 ms. Publish-to-swap holds 9.0-9.8 ms
  before, during and after both sessions, so nothing lasts: a mode switch's cost by the operator's rule (19 Dec). The
  lasting cut, if wanted: build the edit chrome for the selected frame only (most of the delegate's 1550 eager lines),
  as the child-role layer already is.
- [ ] Attribute shared program changes on D1: Waveform's 286 ms worst switch gap (calm, 12 Dec; Extruded
    Bubble's 247 and Shockwave Grid's 217 in the same run), and Neon Lake's and Extruded Bubble's native draw pausing
    ~265 ms with Qt's own render pass ~145 ms (`quick_before_rendering`), a render-thread stall at the program change
    (their pipelines: 19 created in 9.2 ms and 48 in 11.3 ms, so not pipeline creates); attribute it inside the core's
    program change (target allocation, texture and mesh uploads, first records) before any fix.
  Evidence `visualizers/devcurve/live_check/20261208_step6_switch_*_d1`.

## 8.V Vulkan path

- [ ] 8.V General Vulkan cost: the saver's CPU on native Vulkan is 28-36 % of a core inside a transition run against
  Python OpenGL's (the performance item in [NativeChecks](NativeChecks.md) owns the like-for-like measurement and the
  root cause at the present path, frame driver, trace and sampler), and 8.0's per-frame cost outside the mode's passes.
  - [ ] Attribution (lead, 12 Dec; Spectrum expanded over D1, hidden, 90 a second; the frame trace of
    `display/d1_run/20261212_8c_spectrum_covered_b`, `tools/frame_trace_report.py`). The GUI thread's chain from the
    worker's wake to the present request is about 0.92 ms a frame:
    - the wake to the snapshot, 0.26 ms;
    - the snapshot to the commit, 0.05 ms;
    - **the commit to the present request, 0.61 ms median.** That is `_request_present()`
      (`widgets/spotify_visualizer/quick_presentation_sync.py:275`): the owner's `sync_present` into the native route's
      `sync`/`card` and the mode's presentation (`spectrum_presentation`, `_ortho_item_matrix`, `_host_window_origin`,
      `scene_controller.apply_visualizer_presentation`), rebuilt every frame. About 5.5 % of a core at 90 a second.

    Qt's render-thread phases sum to about 0.26 ms. Split (the lead's probe, 12 Dec; hidden Spectrum take
    `display/d1_run/20261212_8v_probe_present`, 5225 frames): the 0.55 ms is almost all one call, `item.update()` on
    the native `CompositeItem` (`rendering/quick/scene_controller.py`, `request_visualizer_present`), which is Qt's own
    `QQuickItem::update()` (no override in `native/core/src/composite.h`): about 0.34 ms of thread CPU and 0.2 ms
    waiting, per frame, about 3 % of a core at 90 a second. That is the window's update request, so it is
    presentation and wake timing: off limits, and not cut here. The Python around it costs about 0.01 ms.
    - [ ] On a shared delivery regression, trace the gap from GUI snapshot to native swap.
      Leave Qt update, polish, wake and cadence intact.
      Hidden expanded 4K D1 `display/d1_run/20261212_8v_direct_waveform_ribbon` received 1,350
      GUI snapshots but delivered 855 native swaps in seconds 5–20 after first swap (median interval
      17.72 ms). The separate `8v_timed_waveform_ribbon` run delivered 862. At median 1,485 MHz
      and 82% GPU load its whole-run GPU frame median/p95 was 9.76/14.97 ms and the surface
      8.64/13.85 ms. Attribute stalls with paired timestamps before inferring presentation cost.
      The dual reconstruction runs `8v_final_{spectrum,waveform_ribbon}` each matched 1,350 cards.
      - [ ] Use `tools/scheduler_trace_capture.py` where WPR is available to separate wait from
        CPU time. The local sync profile (`20261212_8v_sync_spectrum`) identified repeated window
        math. After bounded reuse the median reconstruction alone fell 156.55 → 99.00 µs on
        Spectrum and 127.50 → 77.50 µs on Waveform. Monitor miss cost during motion (~4 µs extra
        in the forced all-miss CPU probe). No whole-frame saving inferred.
- [ ] Side defect (lead, 12 Dec, `display/d1_run/20261212_8c_spectrum_covered_game60`): under a CPU-starved machine
  the engine worker did not answer its first configure in 6000 ms, so the Visualizer ran in process for the whole run
  (`[SPOTIFY_VIS][ENGINE_WORKER] ... disabling the worker for this run`), adding its logical tick, compute lanes and
  loopback to the main process exactly when the machine is busiest. The fallback is the designed, warned one; the
  defect is that it never re-attempts the worker once it answers. The worker no longer builds presets before its first
  answer (merged 12 Dec); whether that alone keeps it inside 6000 ms under load is the lead's hidden take.
- [ ] Startup (the lazy-preset audit, 12 Dec): the main process still builds all nine modes' presets on its main
  thread inside `SettingsManager()` (`main.py:609` and `:870`, through `normalize_visualizer_section_mapping` and
  `resolve_all_preset_indices_from_mapping`, `visualizer_preset_indices.py:217`), about 1 s of startup; normalising
  needs each mode's Custom index, not its presets. Find whether a per-mode Custom index can be read without a build.
- [ ] Side defect (tooling, 12 Dec): `tools/gpu_load_generator.py --profile game60` on an already busy machine took 102
  s to calibrate, then achieved 0.4 fps at 4 % GPU (22 CPU workers at duty 0.95 starved its own frame loop): the
  reference load did not form, so that take is a CPU-starvation case, not game60. The generator must report a load that
  did not form as a failure (and stop), never as `ready`.

- [ ] **Pixel-identical cut candidates from the 18 Dec survey** (operator, 18 Dec: "document any other potential cuts
  you eyeball as you work"; per pass at display-wide 4K, D1 hidden, `live_check/20261218_*`). Waveform's are [made or
  priced](#8w-waveform-reference) (27 Dec). Neon Lake: the basin surface, about a third of the scene run (shader work;
  the sky behind the basin read as not worth its marking, `shockwave_grid/live_check/20261218_neon_abl_*`, while the
  clock ramped: overturned on 21 Dec by the [waste audit](Vulkan_Waste_Audit.md), and landed as its finding 4). Extruded
  Bubble: the shafts' light-grid march (fewer steps where the grid is empty). Landed from the same survey: Waveform's
  sky after its floor (-8.3 %), the VRS toggles (Waveform's floor 2x1; Extruded Bubble's shafts 2x2, backdrop and kelp
  rock 2x1), Extruded Bubble's defocus sprite cull ([Upscalers_DLSS_FSR](../Guides/Upscalers_DLSS_FSR.md)). Tried and
  dropped: a stencil mark for the transparency resolve (identical, no saving), Extruded Bubble's near-layer gate
  (identical, never closed live; one that asks the glass's own rule is shut for most of a song, 26 Dec,
  [above](#upscalers-that-do-not-save)), the defocus gather's tile skip or scissor (at most 1.3 ms once the sprites were
  culled; landed on 21 Dec as the [waste audit](Vulkan_Waste_Audit.md)'s finding 3, since the layer is often empty).

## 8.0 Shared per-frame work

- [ ] 8.0 The broad per-frame fault (operator, 29 Nov: "There is a broad architectural performance fault. Even
  Devcurve uses 30% GPU when it would use under 10% before"). Devcurve expanded at 4K on Vulkan, D1 fullscreen
  (`display/d1_run/20261129_gpu_attr_devcurve_fullscreen`): about 2.9 ms busy a frame at ~750 MHz, of which the mode's
  own passes are ~1.4 ms; the window is composed by GDI copy. Find and rank what every frame pays outside the mode's
  passes (the native surface and its composite, the Quick scene's whole-window render, card materials, widgets, the
  background presenter, the swapchain format, extra copies or resolves) and fix it at its owner.
  - [ ] Round 2 residuals (8.6 folded in, same mechanism; exact lobe sharing and opaque-cover rejection are landed; the
    time outside the timed command buffer is attributed, 7 Dec above: ~0.35 ms, and the window is composed by GDI copy,
    not flipped as 29 Nov's DWM reading suggested): (b) every full-screen 4K layer that is static or hidden between
    Visualizer frames: skip what the mode's output covers opaquely (exact), fold static layers (the clears that a pass
    overwrites cost nothing measurable since ABI 96); (c) any further provably exact Devcurve per-pixel cut after the
    landed shared-lobe sampling; a 2x2 lobe skip is lossy and waits for 8.9. No mode is "too complex" for a 4090: every
    figure is our code's.
  - [ ] Composite zero-texel discard (built, merged with step 6): its `native_stream_player` identity run; the live A/B
    goes with 8.0's next D1 take.
  - [ ] Lever (c), the mode straight into Qt's pass instead of through the 4K RGBA8 surface (a rounding change that
    removes an 8-bit quantisation, the Vulkan uplift rule: stills and a diff map to the operator at merge):
    evaluate against `composite.h`'s reasons; step 6 is merged. Dimming folded into the background draw:
    rejected (1 LSB on Vulkan at 12 of 16 values).
  - The native core and Vulkan audit is closed: Vulkan costs the GPU what OpenGL does. Its figures and the rejected
    resolve change (never repeat it) are in `Docs/Historical_Work/Native_Core_Vulkan_Audit.md`. Extruded Bubble's
    remaining cost is 8.4.

## Conditional and side investigations

- [ ] **The no-Python GUI stalls are Extruded Bubble's GPU cost under game-like load (attributed 19 Dec; the operator's
      18-19 Dec run).** Visible D1, Extruded Bubble display-wide at 4K, `--game60` (whole GPU 92%), 4 min
      (`.artifacts/evidence/performance/stall_hunt/20261219_visible_d1_eb_game60`): the saver holds about 62 fps
      throughout (frame spacing median 16.1-16.4 ms, p95 27 ms), the same inside and outside photo transitions. Without
      load (`20261219_visible_d1_eb_quiet`, `--gpu-pass-timing`) its `gpu_frame` is 7.3 ms median outside transitions
      and 6.6 ms inside: about two thirds of a 90 Hz frame, so beside a game at 60% the GPU saturates. The 31 GUI-thread
      stalls of 45-64 ms inside Qt's native loop (no Python frame) all fall inside photo transitions, which on the
      covered display are Crossfades as designed (`[TRANSITION][BATCH] covered ... runs Crossfade`; the rotation log
      line names the other displays' effect): the Qt Quick-driven crossfade makes the GUI thread sync every frame, and
      it waits there on the saturated render thread; outside transitions it rarely syncs. Card-sized Bubble without
      load, with a native build download mid-run, stalls nothing (`20261219_visible_d1`, `_recover`). Levers: Extruded
      Bubble's own GPU cost (8.4; the defocus sprites' exact cull of 19 Dec takes about 4 ms off a 4K frame,
      `near_defocus` 5.3 -> 1.2 ms, pixel-identical: Docs/Guides/Upscalers_DLSS_FSR.md; re-run with it, 19 Dec 12:16,
      the same plan and load on module 33bcabac, `20261219_visible_d1_eb_game60_cull`: GUI stalls 17 in 200 s against 31
      in 240 s (5.1 against 7.8 a minute, the largest unchanged at 63 ms), frame spacing inside transitions median 14.5
      ms against 16.1 (p95 25.9 against 26.9), outside 17.9 against 16.4 (p95 27.2 both); not a clean A/B, the
      Workhorse's pytest load ran beside it, and today's game60 budget is spent, so a quiet re-take waits for the next
      session); and whether the covered Crossfade is visible at all through an opaque display-wide mode (if Extruded
      Bubble's glass samples the photo it is, else drawing it is hidden work). Measured beside it, no cause named:
      inside a quiet covered Crossfade the frame spacing is median 9.5 ms, p95 17.2 ms, against 11.1 and 13.4 ms
      outside. Not the fix: no transitions while fullscreen (operator, 19 Dec). The run's other stalls are settled
      (Arrange, the Feeds-closing save and new rows, Settings opening, the exit census; 5f7b66476). Analysis:
      `.artifacts/evidence/performance/stall_hunt/xfade_gpu.py <trace.bin>`.
- [ ] **Beside a game (the operator's run, 21 Dec, a Switch 2 emulator over Kelp display-wide at 4K, RTX 4090):** the
      saver held 90 fps for the ten minutes the two ran together (about 20 s at 65 fps, one 0.42 s gap, as the emulator
      started); the card read mostly 60-85 % by the driver, 224-304 W, against 33-43 % and 195-220 W for Kelp alone and
      86 W for the card-sized visualizer. The emulator's own frame rate is not in our logs. Kelp display-wide is about a
      third of a 4090, so a card a third as fast has nothing left for a game (an estimate), and nothing makes the
      Dashboard back off when one starts. Whether it should is the operator's decision.
- [ ] **Extruded Bubble's glass run at 4K: 4.5 ms median, 14.4 ms p90 where the bubbles come close (found 19 Dec, the
      upscaler placement).** The near-gate take re-recorded through the Vulkan identity route with code variant a (Kelp
      Habitat on; every earlier Extruded Bubble cost had it off, the identity run drew Vulkan-only controls off),
      `native_stream_cost.py --scale 4k`, `.artifacts/evidence/performance/upscalers/20261219_eb_kelp` (`cost_4k`,
      `cost_4k_from1440`). Over inputs 1440-1680 the frame is 9.4 ms median, 19.4 ms p90 on the RTX 4090, and the glass
      run (shells, clusters, beads, trails, near kelp: the transparency target at the scene's 2x samples) is 4.5 ms of
      it at the median and 14.4 ms at p90; over 1200-1440 the same run is 0.7 ms. The opaque scene run (kelp, rock,
      backdrop, specks) is a steady 2.64 ms, the shafts 0.67. Next: which stream and what per-fragment work makes the
      near frames' glass cost (overdraw of large near shells, per-sample shading at 2x, the refraction reads), each
      change lossless and pixel-proven as the defocus cull was; **Done 21 Dec, both pixel-identical** (1,380 frames of
      six Auto Rotate takes byte-equal: Kelp, Night Water, Ember Drift, native and DLSS;
      `.artifacts/evidence/performance/hidden_bubbles`): (1) a sphere crossing the near plane drew a full-screen quad,
      so every microbubble level with the eye, however far to its side, was tested at every pixel (made to blend, the
      beads cost 11.6 ms); its quad now bounds only the part past the near plane (`sceneSphereClipCorner`). (2) A quad
      stands at its sphere's nearest depth and the glass declares `depth_greater`, so what lies behind rock or kelp is
      refused before it is shaded. What it saves follows how many dots are level with the eye: native 4K frames of Night
      Water 5.9 to 5.6 ms and Ember Drift 8.7 to 8.0 (6-8 %), the 19 Dec Kelp fixture 1.9 to 0.19 ms (p90 of the frame
      11.3 to 8.8), Kelp Soft Focus live nothing at the median (2.6-2.7 ms both). Tried and left out: skipping the
      ordinary bead look that Atmosphere of a half and more replaces whole (three runs each way overlap; it also moves
      about 3 pixels in 8.1 million by one level, the compiler's rounding). Live on 21 Dec (defocus cull, VRS and DLSS
      in) Soft Focus display-wide is 3.8 ms median, p95 4.6, with music and Auto Rotate, a third of a 90 Hz frame. What
      is left that costs no pixel: the shafts' march through empty light grid (0.71 ms by the orbit take's units), and
      the opaque scene run (kelp, rock, backdrop: 2.3 of 5.4 ms on the Soft Focus take, native 4K), which draws leaves
      before the rock that hides some of them: measure the order before changing it. The probe's six faces and prefilter
      (about 0.5 ms) and the kelp's light sweep (0.33 ms) are redrawn each frame because water and kelp move: drawing
      them less often changes pixels, so it needs sheets. A primitive that touches Extruded Bubble is measured on this
      take before and after, unit by unit, and presets that do not use it must not move.
  - [~] **A near bubble's glass, what a pixel pays for (27 Dec, 4K).** Night Water draws the traced look (Atmosphere 0):
    eight rays a pixel wherever the ball turns away (64 % of its disc), each a walk through the hollow ball, about five
    cube reads, five light lobes and 32 reads of the frame behind. Of about 7.5 ms for a bubble of four fifths of the
    picture's height: the frame reads 4 (3 of it because they lie far apart), cube reads 1.4, lobes 1.2, the eight paths
    kept in an array 1, fill and blending .8, film .2, the dissolve's test .1. **Built, the same picture to the bit:**
    each path is weighed as it is found instead of kept in an array, and the light's aim is found once a pixel: the
    glass step takes a tenth to a sixth less there, big or small. The whole picture, read with the card awake: 71 to 65
    % of the card in Night Water's loudest moment, 46 to 42 on average; the clear look gains nothing (Deep Red Ocean 53,
    Kelp Cathedral 39). The lead's own check at 4K: 288 pictures of eight presets and four songs, and 63 in a row under
    DLSS and under FSR in Night Water, under DLSS in Kelp, all the same to the bit; under FSR Kelp differs from start to
    start with the old glass too, a little and not to be seen, so a proof there draws each side several times
    (`.artifacts/evidence/visualizers/extruded_bubble/glass/20261227_lead_check/`). Kelp Cathedral, Abyssal Lanterns and
    Ice Passage draw the clear look (one ray, 48 frame reads, half to two thirds of the step): nothing exact was found.
    **Not exact, so not built:** a quarter of the reads for each of the eight rays (Night Water's glass x.56 big, x.68
    small; up to 35 of 255 levels in 1.5 % of the pixels); one ray as far as three quarters of the disc for bubbles over
    100 px (x.83, x.88; 21 levels, .9 %); both (x.51, x.67). **Built after it, one level apart at most: the eight rays'
    reads of the frame behind taken in turns** (all their first reads, then all their second), so that neighbours in
    time are neighbours in the picture. Only a bubble whose radius is over 60 px does it, chosen by one figure for the
    whole bubble; a smaller one keeps its order to the bit and pays nothing for the choice. A great bubble's glass costs
    x.76 of what the exact cut left, middling ones x.89 to .93. Night Water: 64 to 53 % of the card in its loudest
    moment, 42 to 35 on average. At 4K 15,733 cut-outs of bubbles (250 pictures in a row, 3,256 of the cut-outs before
    the water's surface or on its rim) and 12,659 drawn in both orders whatever their size: never more than one level,
    so a bubble that grows over 60 px does not jump. Kelp, Abyssal Lanterns and Ice Passage are the same to the bit,
    Kelp under DLSS and FSR too. The lead's own look (27 Dec, four songs, eight presets, 348 pictures): Night Water one
    level apart at most in .0004 % of the pixels, the others the same to the bit, and twelve pairs of big bubbles before
    the surface with nothing to tell them apart. Under DLSS and FSR two starts of the same glass differ more than the
    two glasses do: with four starts a side the old and the new fall into the same groups. Evidence:
    `.artifacts/evidence/visualizers/extruded_bubble/glass/20261227_lead_check_turns/`. Not yet run in the real app.
- [ ] 8.19 Decay wobble/judder on falling bubbles, Bubble and Extruded Bubble (operator, 30 Nov: "a little bit of wobble
  as a bubble decays which breaks the feeling of smoothness"; the earlier ease + aim attempt was reverted, "you ruined
  EB reactivity"). **Later work: after the QoL round (section 1's Order step 11), before the new modes (step 12).** Any
  change needs the operator's explicit approval first, shown: lag/latency/reaction measurements (rise AND fall onset
  lag, drawn radius against the unsmoothed path; falls are latency too) and 10 s quality-88 WebPs of before and after
  showing the difference. No fall smoothing that delays a fall.
- [ ] Extruded Bubble near-defocus residual: after the landed lens-budget correction, inspect the fine-gather hand-over
  around 8 px and highlight-sprite coin chains on bright rims; shader work belongs with 8.4, not baseline capture.
- [ ] **Shared Extra Calm quality edge:** carry Spectrum's demonstrated tiny alternating-input latch cycle into the
  separately authorized 8.19 mechanism review. Extra Calm is optional/default-off and the shared implementation is
  unchanged. The port has no identified wiring blocker, but increasing Calm is not guaranteed to reduce every final
  motion metric. Preserve the retained counterexample; do not retune Bubble/EB or solid-bar hysteresis under this item.

## 8.10 Quality controls

- [ ] **8.10 3D Quality architecture + granular user controls** (operator 29 Nov / expanded 4 Dec). Keep the General
  -> family -> mode High/Balanced/Performance/KAK inheritance and split the budget tier from individually useful
  quality mechanisms. Binding design and implementation order: `Docs/Future_Work/Scene3D_Quality_Architecture.md`
  (Render Method: its section 6).
  - [~] **8.10a God-struct avoidance first.** Inventory every `Scene3DDetail` field and consumer, keep today's
    pictures, add one typed quality-feature registry/resolver (`scene3d_quality.py` stays the tier authority; mode
    descriptors declare supported feature IDs); no ever-growing dataclass, no per-mode Settings builders. The registry
    is built (`core/settings/scene3d_quality_features.py`); the inventory is what is left.
  - [x] **8.10b Descriptor-driven 3D Quality UI.** Per active 3D mode its Detail row plus only the controls it has
    admitted; presentation quality, never preset or Studio values. The page is built and accepted as the design's 8.1
    has it (operator, 19 Dec): one card a mode, each control showing its own value, `Now:` only where a device decides.
  - [ ] **8.10c One Render Method path; Native/MSAA first.** The Render Method row `Native | DLSS | FSR` is built and
    accepted (no Auto on that row; [Upscalers guide](../Guides/Upscalers_DLSS_FSR.md) owns it). Open: Native's
    subordinate row (Anti-aliasing Off / 2x); never Native MSAA and temporal reconstruction at once;
    exact old Auto behaviour preserved before any default change.
    - [~] 2x is the visualizers' most (the operator, 8 Dec: "even just going to 2x MSAA maximum would be a gain if
      nothing breaks"; rule: `Docs/Future_Work/Native_Core_P3_Decisions.md` D14 point 7's amendment):
      `scene3d.SCENE_SAMPLES_MAX` 2, enforced by `scene_samples`; High's `overlay_samples` 2 (EB, Neon Lake, Sphere);
      Waveform's fixed 2; Extruded Spectrum's Smooth Edges the tier's count on, single-sampled off. Transitions keep
      their Antialiasing choice. Whole frame at 4K Vulkan: EB 7.30 -> 7.01 ms, Neon Lake 3.11 -> 2.76, Waveform 3.59 ->
      3.22, Extruded Spectrum 0.186 -> 0.102, Sphere 0.229 -> 0.203 (relative figures; evidence
      `visualizers/msaa_2x_vs_4x/20261208`). Stores re-baselined with this reason
      (`visualizers/*/store/20261208_msaa2x*`). Decisions: not TAA (motion vectors for every procedural surface,
      ghosting on beat-driven flashes, history breaks the deterministic stores; temporal AA belongs to DLSS/FSR's
      admitted modes); not SMAA as a default (an added pass that softens stars, sparks and distant bubbles and shimmers
      in motion). Neon Lake's stair-steps are its ray-marched surface, which no MSAA count touches: analytic (fwidth)
      antialiasing there, inside 8.3.
  - [x] **8.10d VRS user-controllable only after renderer admission under 8.9:** per admitted mode one switch, on by
    default at every tier (operator, 18 Dec: "even on high unless I say otherwise"; on is the mode's accepted recipe,
    never blanket 2x2). Built for Extruded Bubble and Waveform Ribbon; in Concrete Rain the switch does nothing yet ([at
    work](#upscalers-that-do-not-save)). The stored choice is kept and an unavailable reason shown on OpenGL or
    unsupported hardware; never an OpenGL VRS twin.
  - [ ] **8.10e Later quality controls** (reflection, shadow, atmosphere, soft-layer resolution, surface quality) use
    the same registry only when they matter. Frame Generation is open as an option, not built (quality design, 6.4); 3D
    Transitions gain no DLSS/FSR controls without a measured need; mesh shaders, subgroups, raw Vulkan and the like are
    never user controls.

## 8.3 Neon Lake

- [ ] 8.3 Neon Lake's scene run (seven passes into one 2x MSAA 4K target with three colour outputs and depth): the
  surface is 3.78 ms a frame at 4K expanded and boost clocks (7 Dec attribution above; 6.60 in the 29 Nov survey). Split
  it, then drop what no pixel needs (unused outputs, samples where no edge needs them, resolve cost). Its draw rate is
  89.6 a second at idle (63 on 29 Nov); use game60 if a load run is needed.
    - Since 17 Dec the mirrored sky is drawn once into a map (Neon Lake's reference, "The sky the lake mirrors").

## 8.4 Extruded Bubble

- [ ] 8.4 Extruded Bubble: its load is work again since it is among the heaviest modes (26 Dec: the plan's core line,
      item 5; on 7 Dec it was no concern). Left: the fused near-lens fade defect below and the near-defocus residual
      above.
  - [ ] Defect (operator, 30 Nov, Vulkan, E1's D1 run): a bubble near the lens should blur and fade out, but when it has
    fused with another only part of the fusion vanished, leaving half a fused formation cut off (the cluster shader
    faded and blurred each member by its own lens factor while the fragment blended the members by the union's
    smooth-min weights). Operator, 8 Dec: formations never unfuse, so pops and lifetime are shared.
    - [~] Built 8 Dec: render, one lens factor (members' least) and one lens circle (members' largest) for the whole
      formation (`CLUSTER` in `gl_programs/extruded_bubble_glass_glsl.py`, packs rebaked by
      `tools/eb_native_shaders.py`); logic (`extruded_bubble_simulation.py`): a member that starts to pop or to leave
      takes every member with it at the same step, a leaving formation's members fading in
      proportion. Fade-in differences stay blended by the weights.
      Stills `visualizers/extruded_bubble/near_lens_fusion/20261208_formation_stills`; tests
      `test_a_formation_pops_and_retires_as_one` and the prune test; EB's L and P re-baselined with this reason.
      Unaccepted: the operator's look; OpenGL still to check.

## Proof and conditional quality work

- [ ] 8.7 Tools the boxes need: reuse the completed resource/player mappings and selected native readiness; remaining
  mode-specific admission is still required before claiming all-nine-mode accepted stream cost
  (`tools/visualizer_replay/native_stream_cost.py`: offscreen per-pass cost on both APIs). The usage log records the GPU
  clock; a per-pass split inside one Vulkan target's run; the card backdrop's GPU time reaches the timer readout.
  - [x] The exact-optimisation proof on Vulkan: `owner_render_parity --native --api vulkan` runs (display placement).
- [ ] 8.8 Once a mode's boxes pass: its full reactivity check (the store compare against stored hashes), once (guide
      1.1).
- [ ] 8.9 Lossy levers last, each with stills for the operator. VRS, DLSS and FSR are built (8.10). Left: the heavy
  scenes below full 4K when expanded (N4.f2's reduced-resolution layers), and fewer samples. For a further pass under
  VRS follow `Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6 exactly: start with one measured smooth
  expensive pass at 1x1 vs 2x2, query the legal rate for that target's MSAA count, and never blanket coarse-shade
  lines/dots/particles/silhouettes/UI. Image-based VRS is phase two only if the simple per-draw A/B wins. A mode's VRS
  row is added only through the quality-feature registry once its experiment passed (8.10d), never as a setting of its
  own. The same research section owns the exact attachment load/store/resolve audit (folded into 8.0/8.3/8.4) and keeps
  subgroup operations consumer-specific until a compute/mesh kernel profiles as a real reduction/scan/compaction
  bottleneck.
