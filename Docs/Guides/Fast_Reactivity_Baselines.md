# Reactivity Baselines: Two Tiers (native Vulkan only)

Decided by the operator on 30 Nov 2026, after the recordings were lost and the old stored runs (whole songs, many
variants, OpenGL as well as Vulkan) proved too slow to redo. This doc owns the method. `Native_Parity_And_Timing_Proof.md`
section 6 owns the general rules: re-baselines are a lead decision with a reason, and a moved hash is investigated
before it is re-captured. The tools do not implement this method yet; the checklist at the end lists what they need.

## 1. What a baseline is

A baseline is a stored set of hashes for one mode. A later run of the same takes, with the same frozen settings, must
reproduce it exactly. Everything runs on the native core on **Vulkan**, the default backend. No Python renderer and no
OpenGL draw anything. OpenGL is the fallback backend and is checked only by a change that touches it.

There are two layers:
- **L, the reactivity.** For each input, the digests of what reached the core: the record (what the music drove),
  the settings, the card, the packed blocks and the geometry writes. A change in how the mode reacts to the music
  changes L at the first input it touches.
- **P, the fidelity.** Each drawn frame's Vulkan readback hash. A change in what is drawn changes P at the first frame
  it touches.

Both need byte identity, against **native Vulkan before** the change.

**L runs on every take and clip. P is a single 60 s take per mode, drawn offscreen at 4K** (operator, 30 Nov): the
expanded card at the product's real size, 3840 x 2112 device pixels (`native_stream_cost.SCALES["4k"]`). It uses the
same delivery stream as L, so it is the frames the product would draw, not a small harness card.
- Tier 1 draws P on `human_heavy1`: the most bubbles, wakes and ghosts, so the most drawing to go wrong.
- Tier 2 draws P on its 60 s take, nightsolong by default.

L holds the reactivity on every regime. P proves the drawing at full size, on the take that exercises it most.

**A baseline is captured only after the mode's reactions are accepted.** The hashes prove "unchanged", never "good".
Before a mode's first capture or a re-capture, the operator accepts its reactions on the response view (section 8) and
a live look. Bubble is not accepted yet (30 Nov: "breathing is poor, sustained response is poor"), so its Tier 1
capture waits for that.

Full songs and judging by eye belong to the tooling: the response tools, live checks and offscreen renders. They are
never part of a baseline run. A baseline only answers "did anything change, and where first".

## 2. Two tiers

Every mode with a native route has a tier, recorded in `reactivity_store.TIERS`. A new mode gets its tier when it
is added, assigned by the operator or by the agent that adds it, and the assignment is written in this table.

| Tier | Meaning | Modes now |
|---|---|---|
| 1, high risk | A complex simulation whose reactivity has broken before, often in ways that only show late in a song | Bubble, Extruded Bubble |
| 2, low risk | Simpler reactions; a light fingerprint is enough to flag a loss | devcurve (Spline Curve), extruded_spectrum, oscilloscope, shockwave_grid (Neon Lake), spectrum, sphere, waveform_ribbon |

To move a mode between tiers, record the decision here with its reason.

## 3. Takes and clips

The takes are the operator's recordings in `logs/visualizer_recordings`, re-recorded on 30 Nov:
1985_loud1, anything_mixed2, cindarellaman_heavy2, dontyouseemetrying_mixed, growingpains_triplehitbeat,
human_heavy1, nightsolong_acousticsoft1 and ragdoll_quiet_intro_loud_end1.

**Tier 1: three 60 s takes, plus an 8 s clip from each of the other five.**
- 60 s: `human_heavy1` (sustained heavy), `nightsolong_acousticsoft1` (soft acoustic), `1985_loud1` (loud).
- 8 s clips: `ragdoll_quiet_intro_loud_end1`, `anything_mixed2`, `cindarellaman_heavy2`, `dontyouseemetrying_mixed`
  and `growingpains_triplehitbeat`.
- Ragdoll's clip sits on its quiet-to-loud change. None of the three 60 s takes now has a quiet intro, and that edge
  is where a level learned from silence shows: a floor, presence, or the onset threshold.

**Tier 2: one 60 s take, plus a 6 s clip from each of three others.**
- 60 s: `nightsolong_acousticsoft1` by default. A mode may name another take when nightsolong cannot exercise it
  (record why here).
- 6 s clips, one regime each:
  - `human_heavy1`, on a sustained loud passage at least 30 s in. This is where kicks went muted mid-song and where
    breathing shows.
  - `ragdoll_quiet_intro_loud_end1`, on its quiet-to-loud change.
  - `anything_mixed2`, on its densest onsets.

**Choosing a clip's position.** It is chosen once, from the take's own music envelope (`waveform_music_response.py
music`: RMS dBFS, 30-150 Hz energy, spectral flux), and stored as a start input. It is never typed as a guess in
seconds. A re-recorded take gets new positions and a new baseline (section 6).

## 4. Dynamics: clips are warm, never cold

The mode's state in a clip depends on everything before it in the song. Through the shared pipeline:
- presence is loudness over its own 6 s running level;
- passage intensity eases over about 1.5 s;
- onsets are judged against the transient bus's adaptive threshold;
- the bars' AGC follows the song.

Each mode also accumulates its own state: Bubble's population, wake and ghost; Extruded Bubble's chains and drift;
every smoothing and envelope.

So:
- **A clip's logic runs from the take's first input, with every adaptive setting on as frozen.** Only the hashing
  starts at the clip. This is the existing rule (proof guide section 3, "Adaptive state is never restarted inside a
  take"), and it is what the operator's "an additional 5 s from the middle of the song with dynamics on" means. The
  logic up to the clip is cheap next to drawing.
- **Clips are L only, and nothing is drawn for them.** P is the single 4K take (section 1), drawn whole from its
  cold start, so the mode's GPU history (proof guide section 5's table) warms as it does in the product.
- **Late-song drift is covered by the 60 s takes**, which run whole from a cold start. The halves are reported apart.
- **Dynamic Floor is off in both frozen presets.** By the Parity+ rule nothing may rely on it, since it learns a level
  from the track. The pipeline's own adaptive parts listed above stay on, and so does Extruded Bubble's Adaptive
  Sensitivity, which is on in its preset.

## 5. Frozen settings

Presets are mutable: they are never tested, and nothing reads a preset at run time. Each tier uses one frozen copy of
values, stored beside its hashes.

**Tier 1.** A copy of one curated preset per mode, taken on 30 Nov 2026 from the preset files as last changed at
a259117e8. It is never updated from the preset afterwards.

| Mode | Source | Frozen copy | sha256 |
|---|---|---|---|
| Bubble | `presets/visualizer_modes/bubble/preset_2_going_down.json` (Preset 2, Going Down) | `tools/baselines/reactivity/settings/bubble_preset_2_going_down_20261130.json` | `3458e849adc9f63bc13a541df5fcc664e12c8a0a71c2ac03ac9168207dbee363` |
| Extruded Bubble | `presets/visualizer_modes/extruded_bubble/preset_1_night_water.json` (Preset 1, Night Water) | `tools/baselines/reactivity/settings/extruded_bubble_preset_1_night_water_20261130.json` | `8bb8b14fcef56a9f328a6f841111d8a0c524ac64fffad8fa3d208a7e52fb31ab` |

The run applies the copy's `snapshot` values over the defaults. Only these settings are tested. A change that only
matters under other values (another Choice offer, a variant, a placement) is outside the baseline and needs its own
targeted check.

**Tier 2.** The fingerprint settings used before: `owner_render_parity.VARIANTS["a"]`. That means 37 % of each
admitted range, each Choice's second offer, and every Toggle on. These are code-defined and stable, and the set
records their digest.

Changing a tier's frozen settings is a re-baseline (section 6).

## 6. What a stored set records, and how a compare starts

A stored set is one file per mode and layer, xz-compressed, in `tools/baselines/reactivity/`. It is never part of a
build (`test_qtquick_build_packaging.py`). Its header records what the hashes are against:
- the mode, its tier, and the reason and date of the capture;
- for each take: its name, **the sha256 of the recording's contents**, its length, and each clip's start input and
  length;
- the frozen settings file and its sha256;
- the module: its ABI, commit and pyd sha256;
- the Vulkan driver version, the GPU, and the Qt version;
- the measured time of each run, which the tools use for their estimates.

**A compare checks the header before any frame:**
- A different recording, a different settings file, or a different driver or Qt is reported as exactly that, never as
  an unexplained "input 0 differs". This closes the gap found on 30 Nov, when the store kept only take names.
- After a driver or Qt upgrade, P is expected to need a decision. L, which does not depend on the driver, still
  judges.

**A re-baseline** is `--store capture --reason TEXT`, a lead decision, as in the proof guide section 6. Due now:
- Bubble and Extruded Bubble, because every take was replaced on 30 Nov and the stored files are stale;
- every Tier 2 mode, because none has a set yet.

A mode's **first capture draws Vulkan twice**, to prove its frames are identical run to run on this driver. Bubble's
and Extruded Bubble's were. A mode that differs run to run only by speckle gets the accepted tolerance, and is never
hunted (the speckle rule).

## 7. What it catches, and what it does not

**Caught:**
- **Breathing.** Pumping from an adaptive or normalising response changes what the music drives, so L moves.
  Because it builds over the song, it is caught by the 60 s takes and the warm late clip.
- **Lost reactivity.** A dead, pinned or muted response moves L. A change in what is drawn for the same reaction
  moves P.
- **Flicker in what is drawn,** such as alpha popping, a bubble blinking, or a shader change: P moves on the
  affected frames.

**Not caught:**
- **Judder or flicker from timing:** a dropped or repeated frame, or pacing. The runs replay input by input offline.
  That is T's job (proof guide, "Hashes never prove timing"), for example `tests/test_bubble_render_judder.py` and the
  live check.
- **A defect already in the baseline.**
- **Settings outside the frozen copy.**
- **The OpenGL fallback.**

**A hash says that something changed, not whether the change is better or worse.** When a compare fails, judge it
with the response view below and the pictures of the first differing frame.

## 8. The response view (bundled with Tier 2, and used for Tier 1 fails)

`waveform_music_response.py` was built for more than Waveform:
- its `music` step (the take's own envelope from PCM) and its `report` step (music traces with each response
  overlaid, a loudness-to-response scatter coloured by time in song, saturation and dead shares, early-against-late
  spread) are generic;
- `response` is per mode. Waveform has it, Extruded Bubble has `extruded_bubble_music_response.py`, Neon Lake has
  `neon_lake_music_response.py`, and Bubble has `bubble_response_comparison`. Each other Tier 2 mode needs a small
  response adapter with its own visible measure.

It draws nothing, and costs about one logic replay.

It is kept light: a capture stores its report as the set's reference picture, under 1 MB, beside the hashes. A
compare that passes does not run it. A compare that fails runs it on the failing take, before against after, so a
loss shows as response pulling away from the music: saturation, a dead zone, re-scaling late in the song, or spurious
motion.

## 9. Use

1. **During an optimisation (scoped):** L on the one take the change can touch. Add P only when the GPU work
   changed. On a fail, stop at the first differing input or frame.
2. **At the end of a mode's optimisation pass:** that mode's whole set, L and P.
3. **After a driver, Qt or shader-compiler upgrade:** every set. A moved hash is investigated first, and a
   re-baseline needs its reason.

**Costs.**

Measured on 30 Nov at Bubble's rates:
- L takes 36-40 s per 60 s take. A clip also runs its logic from the take's start, about 20-25 s for a mid-song
  clip.
- Vulkan P at the small harness card plays a 60 s take in 100-115 s.

Estimated, to be measured on the first 4K capture:
- 4K P reads back about 32 MB a frame, so expect about 3-5 min per 60 s take. A first capture draws it twice
  (run-to-run identity, section 6).

The tools print the estimate first and refuse past 10 min without `--full`, as now.

Each row is a full set: L on every take and clip, plus P on the one 4K take.

| Set | Baseline (once) | Full proof (end of a pass) | Scoped proof (L only, one take) | Scoped proof with P (GPU changed) |
|---|---|---|---|---|
| Bubble, Tier 1 | about 11-15 min (L about 4, P twice about 6-10, response view about 2.5) | about 7-9 min | about 40 s | about 4-6 min |
| Extruded Bubble, Tier 1, as the tool is now | about 55 min | about 45 min | 6.5-8.5 min | about 11-14 min |
| Extruded Bubble, Tier 1, L overhead cut to real time | about 15 min | about 8-10 min | about 1 min | about 5-7 min |
| One Tier 2 mode (Bubble's rates) | about 8-12 min | about 5-7 min | about 40 s | about 4-6 min |
| All seven Tier 2 modes | about 1-1.4 h, once | only the modes a change touches | | |

The response view runs only when a compare fails, at about 1 min per take.

**Extruded Bubble's L is the exception.** It was measured at 6.5-8.5 min per 60 s take, under load, so Tier 1 would
take about 35 min. The product ticks Extruded Bubble's logic at 90 Hz in real time, so a 60 s take's logic should
take a minute or less. The extra time is the tool's own overhead, not the mode's. Measure it on a quiet machine and
cut it before Extruded Bubble's Tier 1 capture.

## 10. Storage and instructions in the repository

`tools/baselines/reactivity/README.md` states:
- what each file holds: its mode, tier, layer, takes and sha256s, settings and module;
- what it is judged against;
- the commands for scoped, full and capture runs.

The README and the headers are written by the capture, so the instructions never drift from the hashes.

## 11. Tool changes this needs (not done)

- [ ] `reactivity_store`:
  - `TIERS`, and the tier's takes and clips in place of `ACCEPTED`;
  - `P_APIS` Vulkan only for every mode;
  - delete the OpenGL sets and the OpenGL double draw;
  - the header of section 6, with the check before any frame.
- [ ] `native_record_identity`:
  - `--settings-file` to apply a frozen copy;
  - clips as a start input and length: logic from the take's first input, digests compared from the clip's start;
  - the clip positions chosen once from the music envelope and stored.
- [ ] `native_stream_player`: `--scale 4k`, as `native_stream_cost` has it, for the single 4K P take.
- [ ] The response view: stored with each capture and run on a fail. A response adapter for each Tier 2 mode that
  lacks one.
- [ ] Extruded Bubble's L overhead (section 9).
- [ ] Re-capture Bubble and Extruded Bubble (Tier 1). Capture each Tier 2 mode once.
- [ ] The README of section 10.
