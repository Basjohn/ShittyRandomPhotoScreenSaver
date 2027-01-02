# Proving a Visualizer Change

The one guide to our proofs: which one answers which question, the commands, how to read the answer, and the rules
behind them. A rule stands once, here.

**What we protect:** the reaction to the music, the picture, the smoothness, the cost. Each has its own proof, and none
speaks for another. Everything is judged on Vulkan with the native core.

- To prove a change: sections 1 to 6.
- Smoothness and cost: 7.
- When a proof runs and how long it may take: 8.
- Stored proofs: when they are taken again 9, what they hold and who may change it 10, pixel keys 11, the log 12.
- Special tools: 13.

## 1. Which proof

| Your change | Prove it with | Time |
| --- | --- | --- |
| Faster or tidier drawing, the look unchanged: a shader, a pass, culling, a new core module | The mode's pixel keys (2). Then before against after (3), where the keys do not show the case | 3 to 50 s a mode, every mode in about 3 minutes; 1 to 2 minutes a passage |
| Logic, reactivity, settings, packing | One stored stretch that your change can break (4) | .5 to 2 minutes |
| A look changed on purpose, as the operator asked | Look at before and after; then take that feature's own keys again (2) | a minute |
| A mode's pass ends | Every stored stretch, once, by the lead (4, 8) | 1 to 20 minutes |
| Interface, tools, reports | Their tests. None of these | |

A picture proof says nothing about the reactions, a reaction proof nothing about the picture, and neither says anything
about speed or smoothness.

Every run that draws or replays goes through `python tools/run_turn.py --what "who: what" <command>`.

## 2. Pixel keys: is the picture still the picture?

Two pictures for each feature of each mode are stored as sums in `tools/baselines/pixels/<mode>.json`. The keys are
`bare` (all features off), one per feature (only that one on) and `all`.

```powershell
python tools/visualizer_replay/pixel_keys.py check extruded_bubble
python tools/visualizer_replay/pixel_keys.py check extruded_bubble --pictures DIR
python tools/visualizer_replay/pixel_keys.py take extruded_bubble --feature lanterns all --why "what the operator asked for"
```

| What changes | What is done, in the same commit |
| --- | --- |
| Nothing in the look: an optimisation, a new core module, a tidier shader | `check MODE` (3 to 15 s a mode, Waveform and Extruded Bubble 35, Concrete Rain 50; every mode in about 3 minutes). It must say SAME |
| One feature's look, as asked for | `take MODE --feature NAME all --why "..."`, with the keys that stand under it; then `check MODE`: every other key must be as it was |
| A new feature | Its key in `FEATURES`, then `take` that key. The older ones hold it at its off value (10) and are not taken again |
| A feature goes | Its key out of `FEATURES`, `drop MODE --feature NAME`, then `take` of `all` |

| It says | It means | Do |
| --- | --- | --- |
| SAME | Those pictures are equal to the bit | Go on. Ask yourself whether your case is in them at all; if not, 3 |
| Only the key of the feature you were asked to change moved, with those under it and `all` | As wanted | Look at the pictures, take those keys, `check` again: every other one SAME |
| Any other key moved | Damage, until it is explained | Find it. Never take a key to make the check pass |
| Another card or driver | Rounding may differ | Draw the tree before your change on this card too (3) |

## 3. Before against after: a preset, any view, full size

```powershell
git worktree add --detach D:/Temp/Scratch/SRPSS/<name> <commit before the change>
python tools/visualizer_replay/same_pictures.py draw D:/Temp/Scratch/SRPSS/<label>/before --mode extruded_bubble --preset 1 --passage 20:50:36 --recording cindarellaman_heavy2 --tree D:/Temp/Scratch/SRPSS/<name>
python tools/visualizer_replay/same_pictures.py draw D:/Temp/Scratch/SRPSS/<label>/after  --mode extruded_bubble --preset 1 --passage 20:50:36 --recording cindarellaman_heavy2
python tools/visualizer_replay/same_pictures.py compare D:/Temp/Scratch/SRPSS/<label>/before D:/Temp/Scratch/SRPSS/<label>/after
```

The lead makes that tree, a builder asks for it. Afterwards the lead takes it away with
`tools/agent_handover.py --retire --nothing-to-merge D:/Temp/Scratch/SRPSS/<name>`.

1. **Choose the passage in which your change can show**, and a loud one beside a calm one.
2. **Open `sheet.jpg`** and see the thing you changed in it. SAME proves only what is in the pictures.
3. **Turn the view by its settings**: `<mode>_turn` (-1 to 1), `_tilt`, `_camera_fov`, `_camera_position`. The automatic
   turning does nothing here: two checks of 27 Dec believed in it and had looked from one side only.
4. **Make it fail once.** Break the thing on purpose, or switch it off, and see NOT THE SAME. A comparison that has
   never differed has proven nothing.
5. **A difference is read, not waved through.** `compare` names the place, the number of pixels and the size. Without an
   upscaler two runs of one tree are equal to the bit (but for Waveform's accepted speckle, 11), so any other
   difference is yours. One level in a few pixels can come from sums added in another order; say so with the figure,
   and the lead decides.
6. **Under DLSS or FSR one start is not like the next.** Two starts of the same tree differ too, by more than most
   changes. Judge under `Native`; for an upscaler draw each side four times and see whether the new ones fall among the
   old ones.
7. The pictures are scratch (about 10 MB each at 4K): delete them, keep the commands and what `compare` said.

## 4. Stored reactions: does the music still do the same?

`tools/baselines/reactivity/<mode>_L.json.xz` holds a sum for every input of a few recorded stretches, in five columns:

| Column | What it is |
| --- | --- |
| `record` | What the music made of the mode in this picture: places, sizes, light, clocks, how much is drawn |
| `settings`, `card` | What the preset and the card give the shaders |
| `blocks` | The same numbers as the shaders receive them |
| `geometry` | What drifts from picture to picture |

```powershell
python -m tools.visualizer_replay.reactivity_plan --mode extruded_bubble
python -m tools.visualizer_replay.reactivity_plan --mode extruded_bubble --case eb_shell_sustained_large_radius --execute
```

The first lists the mode's cases, the second replays one. IDENTICAL: the reaction is as stored. CHANGED: it stops at the
first input that differs and names the column. NOTHING JUDGED or a refusal is no pass.

**CHANGED does not yet say that the reaction changed.** It says that a number is not what it was. Find out which:

1. **Which member.** Compare the names and sizes the store holds with today's, then the values at the first differing
   input. A name that is gone, a member of another size and another value are three different findings.
2. **Which commit, and what for.** `git log -S"<member>"`, and read it. Was it meant? Was it an improvement?
3. **Is it only the form?** A clock that counts whole ticks where seconds stood, wider rows for a new feature, a draw
   that is left out while it would draw nothing: the reaction is the same, its writing is not.
4. **Prove that, by putting the old form back in the replay alone** (never in the product) and replaying against the old
   store. IDENTICAL then proves that nothing else moved. One leftover difference means the explanation is not complete.
   The worked example is [below](#5-a-worked-example).
5. **For a draw that is left out:** 3, with it always on against as it is now. Equal pictures prove that it was empty.

What happens then:

| Found | Then |
| --- | --- |
| The reaction changed and nobody asked for it | The change is mended. The store stays |
| The reaction changed as the operator asked | On the operator's word the lead takes that mode again, naming the decision (9) |
| Only the form changed, proven by step 4, and the change is worth having | The same, naming each form |
| The replay refuses: provenance, a newer feature | Read the reason; `--readmit-provenance` re-admits a store whose values are all identical |

A builder never takes a store again. They report the column, the member, the commit and the proof of step 4.

## 5. A worked example

Extruded Bubble, 27 Dec 2026: thirteen stretches, CHANGED at the first input in three columns.

| What had moved since 22 Dec | Commit | Reaction? |
| --- | --- | --- |
| Seven clocks are two numbers instead of one, so that they stay exact for days | `567146fe4`, `05f567bad`, `2a5317d9e` | No: the same moment |
| The kelp's sway stands beside its current, not in it | `05f567bad` | No: the same sway |
| The bubbles' rows have more room, for the ice; it is empty without ice | the ice, 23 to 27 Dec | No |
| A fused bubble's row names its members, for the frost | `0dc300d25` | No: only frost reads it |
| The near layer is drawn only while a bubble stands in it | `bed972133` | No: an empty layer is left out |

With these five put back in the replay the old store was IDENTICAL. Drawn with the near layer always on and as it is
now, Night Water gave the same pictures to the bit. Only then was the store taken again.

## 6. Mistakes already made here

- A check was believed that never showed the case: the view had not turned, the exit code was hidden by a pipe
  (`| tail`; use `set -o pipefail`), the wrong tool had been started. Read the first lines of what a run says it is
  doing.
- A stored proof was called broken because it said CHANGED. It was right each time: something had moved.
- A key or store was wanted again to get past a red line. That deletes the only witness.
- A long run was split to get under a time limit, or a whole mode was replayed where one stretch would have told.

## 7. Smoothness and cost

No hash sees a late picture. Smoothness is measured in the running program, and only when a change touches the render
thread, uploads, synchronisation, threads or scheduling. Cost is measured only when a gain or a loss is claimed.

**Smoothness.** `tools/visualizer_live_check.py --mode MODE --preset N --seconds 30 --load none` runs the hidden saver
on recorded music, on Display 1 (off: [invisible on Display 0](Orchestrator_Handbook.md#7-hard-limits-the-lead-keeps));
30 s or less for a check, 90 s for a mode's acceptance.
- It gives the frame time (median, p90), late frames and gaps; `core_work` is what the core did (passes, draws, copies),
  which needs no quiet machine.
- `tools/frame_trace_report.py` splits a stall by its kind: waiting for the interpreter's lock (`stall kind=gil`) or in
  the render thread itself. `tools/frame_trace_cadence.py` shows pictures repeated and skipped.
  `tools/visualizer_replay/cadence_parity.py` checks other logical cadences.
- A trace counts only with its `.health.json`: without it bytes may be missing. Even a clean one says nothing about
  sound to light on the display.
- Per mode: `bubble_judder.py`, `bubble_breathing_continuity.py`, `waveform_music_response.py`,
  `neon_lake_music_response.py`, `extruded_bubble_music_response.py`.
- The operator's own load is the condition the product must bear, never an excuse. Only load of ours is a reason to
  repeat a run.
- It passes with p90 no worse than before beyond the spread of two runs, no new late frames once steady, no gap over the
  mode's budget, and the mode's own tool unchanged.

**Cost.** What a scene takes of the whole card is `tools/scene_load.py`'s; one change's gain is timed old and new in
turn:
- both open in one sitting, six pairs an input, three inputs of a take, the clock beside the figures. Two separate runs
  are no comparison.
- The whole frame before its parts: passes overlap, their times do not add up. Take a part out to see what it is worth.
- Make the trial that does all of a saving first, however wrong it looks. If that brings little, stop.
- A timer says what a step costs, never that its result is thrown away: `tools/visualizer_replay/native_pass_waste.py`.
- Two figures the same in every digit: look first whether the shader packs were baked
  (`tools/regen_qrc.py --shaders --check`).
- The shells here set `PYTHONDONTWRITEBYTECODE=1`, the operator's do not. For a first-run or warm-up figure take it out
  of the measured process, run once to fill the cache, then measure.

## 8. When each proof runs, and how long it may take

| Change | Runs | When |
| --- | --- | --- |
| Logic, reactivity, settings or packing in one mode | One stored stretch that can falsify it | While working; stop at the first difference |
| A shader, pass, target, buffer or culling, the look unchanged | The mode's pixel keys; before against after where they do not reach | Once, when finished |
| A look changed as asked | Before and after looked at, 3x, over the operator's wallpapers; its own keys again | When finished, the same commit |
| Render thread, uploads, synchronisation, threads | Smoothness (7) | When touched |
| A mode's pass ends | All its stored stretches | Once, before the merge that closes it, on the module that merges |
| The shared core, for modes already accepted | The modes it can reach, named with the reason before the run | Once |
| A Vulkan, Qt, driver or shader-compiler change; an ABI or packet change that reaches every mode; the shared sound analysis | All keys; all stored stretches, one command a mode; one real frame of each mode looked at | Once a milestone |
| Something only the OpenGL fallback can feel | That backend, named (`--apis opengl`) | Only then |
| Sphere, Concrete Rain | Pixel keys only: they have no stored reactions ([Sphere's task](../Tasks/NativeModes.md#sphere-proof)) | |

The tools print what a run will take before it starts. Over 10 minutes they ask for `--full`, over 15 for one mode also
for `--milestone-reason "..."`: a decision of the lead, never a way round the limit. If a mode's whole set needs longer
than 15 minutes, the tool is at fault, except Extruded Bubble's (about 19 on one thread; accepted 30 Nov).

Every run says how much it judged. Fewer inputs than the stretch holds is a failed proof.

## 9. Taking a store again

A store is replaced, never repaired, and only by the lead. That is rare. Two grounds:

1. **The measurement was wrong while the product was right.** The tool is mended first.
2. **What is recorded has changed and the reaction has not, or has changed as the operator wanted.** Their words, 27
   Dec: "stored proofs do get changed on genuinely valuable changes that do not not destroy reactivity of the whole
   scene". A reaction that has changed without their asking is no ground; it is mended.

No ground: a hash that moved with a change meant to be faster; a difference nobody has explained; a new mode, stretch or
feature (that is added, 10); a new driver, Qt or ABI (compare across it); a run that takes too long.

1. Explain the old store's failure to the last number (4, steps 1 to 5) and keep that evidence.
2. Keep a copy of the old file.
3. `python tools/visualizer_replay/native_record_identity.py --mode MODE --store capture --stored --reason "the
   decision, its date, what moved" --out
   DIR`, with `--full` and `--milestone-reason` where it asks. For one stretch, its own selectors in place of
   `--stored`. It publishes only when every run has passed.
4. The same with `--store compare`, once, against the new file.
5. One commit: the store, what moved, the decision, the evidence's folder. A line in 12.

Pixel keys are taken again by the change that alters a look, its own keys only (2). They need no ruling of their own:
the asked-for change is the ruling.

## 10. What is stored, and why it can be trusted

**The recordings** are the operator's music with its sound inside. They are never committed, uploaded or put into
evidence; git holds their sums and the stretches (`tools/baselines/reactivity/recordings.json`).
`logs/visualizer_recordings/` is a working copy, and the master lies outside every checkout.
`tools/recording_corpus.py verify`, `restore`, `admit`. A worktree gets hard links, so writing into one writes into the
main copy; a folder junction is never made. A changed or missing recording stops a proof; nobody records it again under
the same name.

**The stretches.** `reactivity_plan --mode MODE` lists a mode's.
- *One whole take of 60 s, from the cold start:* `nightsolong_acousticsoft1`; for Bubble and Extruded Bubble also
  `human_heavy1` and `1985_loud1`. It catches what drifts late in a song.
- *Windows of 6 to 8 s,* chosen once by what the mode itself reads (its widest swing, its longest high, its steepest
  rise), stored as input numbers and never chosen again. `samesea_sustainedchallenge` is there because it once caught a
  real fault.
- *Branches of 2 to 8 s,* one for each switch that draws or thinks differently. Where switches multiply (Neon Lake,
  Extruded Spectrum) every pair of values appears in some run; a break that needs three at once can pass.

A window is short in what it judges, never in how it starts: the replay always runs from the first input, because the
simulation remembers.

**The settings** are frozen fixtures (`tools/baselines/reactivity/settings/`), never a preset, quality High. Changing a
fixture is taking the store again (9).

**A new mode** counts as high risk (tier 1) until the lead lowers it, with a reason, after one whole cycle.

**A feature newer than the store** is held at its off value and left out, so a new feature moves nothing old:
- a stored run names every setting, member and card value it judges; a name it holds that is gone today still counts as
  a change;
- a run that switches a newer feature on is refused: the store cannot judge it. The feature gets its own short stretch,
  and nothing older is taken again;
- *geometry* carries no names and is compared whole.

**A comparison refuses before it starts** when a recording, a fixture, a stretch or the module's identity is not what
the store names. Another driver, Windows, Qt patch or ABI is allowed and written down. If only the settings' identity
differs, `--store compare --stored --readmit-provenance` replays the runs and renews the identity when every value is
the same; it changes no value.

**After a failure** the tool compares pooled figures of the reaction (sizes, levels, counts) with those stored beside
the run. That explains, it does not judge.

**Agents may** use any recording to find a fault, and propose a stretch, a branch or a fixture with their evidence.
**They do not** choose what a proof judges, move a window, drop a branch, widen a tolerance, or take a store.

## 11. Taking pixel keys

- The transitions have keys of the same kind (`tools/visualizer_replay/transition_keys.py`), and so has every level of
  the backdrop pyramid (`backdrop_keys.py`), each checked whole in seconds.
- A ceiling on light is held by the keys alone, so a key is never taken anew without its cause.
- `tests/test_pixel_keys.py` draws nothing. It fails when a mode's shaders or the core's ABI are not those its keys were
  last held against, when a switch with settings of its own has no key, and when a key shows nothing.
- The pictures are looked at before a key is taken (`--pictures DIR`): a sum protects whatever is in the picture.
- They are drawn from the frozen settings at 1920x1080 over a mid grey, on which a shadow shows. Where those settings
  hide something (Waveform's burn its ribbons white), the mode wears a quieter look in every key (`LOOK`).
- Concrete Rain keeps settings of its own in its store, and each key waits for a finished street.
- Extruded Bubble has 19 keys: every ice key holds the ice's other parts at none, and `near_layer` has a wide lens and
  great bubbles.
- The weakest keys: Neon Lake's nebula and star glow (few pixels) and Extruded Bubble's `clear_glass` (soft).
- Waveform may differ by one level at two pixels of single frames, about one play in four. That is accepted.

## 12. Stores taken again

| Mode | When | What had moved |
| --- | --- | --- |
| Waveform | 22 Dec, 26 Dec | Camera and framing, the floor's lift; then a ribbon divided in 16 across for 8 |
| Neon Lake | 22 Dec, 26 Dec | Rain and Crescent Gap by intent; then clocks in whole ticks |
| Extruded Spectrum | 25 Dec | Its cast shadow, drawn since 22 Dec |
| Extruded Bubble | 22 Dec, 27 Dec twice | A retired setting; [the five forms of section 5](#5-a-worked-example); a bubble is let go for good at the lens, by intent |
| Bubble, Spectrum, Oscilloscope, Spline Curve | 19 Dec | Named values, on Vulkan |
| All eight | 29 Dec | The form only: members that no shader reads were taken out on 28 Dec (`590a556c8`); put back in the replay, all 66 stretches were the same |

How each mode's stretches were chosen on 1 Dec, and the build of these tools, is in this guide's older text
(`git show 7f17b350a:Docs/Guides/Fast_Reactivity_Baselines.md`, sections 6, 17 and 18). `recordings.json` still names
those sections and is left as it is: its own sum is part of every stored proof.

## 13. Special tools

- `owner_render_parity.py --native --native-only --api vulkan --mode M --recording TAKE --seconds 30 --runs M [--against
  BEFORE/native_render_parity.json] --out DIR`: before against after for a change in the core that needs its stage or
  shader controls (`--stage-control`, `--shader-control`); about 80 s a run.
- `native_record_identity.py --deliveries DIR` with `native_stream_player.py --deliveries DIR`: what reached the core,
  recorded and played again, to find where a difference begins. Diagnosis, no proof.
- OpenGL with several samples a pixel is not the same twice, by one level. Judge on Vulkan.
- A port's proof:
  [the port playbook](Native_Port_Playbook.md#2-the-standard-proof-named-standard-in-each-section).

Bubble's own tools:

- **L:** `tools/visualizer_replay/bubble_parity.py` save/compare and the real-music byte-parity lock (the
  `bubble_fidelity.py` observer), for any change to the simulation, settings or packing; the stored digests through
  `native_record_identity.py --mode bubble --store compare`.
- **T:** `bubble_judder.py` and `bubble_breathing_continuity.py` on recorded music.
- **C:** `bubble_cost_matrix.py` (per pass and stage), `native_stream_cost.py`.
- **A/B of backends or the HUD (Display 1):** `tools/visualizer_live_check.py --mode bubble --display 1` with recorded
  audio, paired runs with `--app-arg=--graphics-backend=vulkan` or `=opengl`; `--no-perf-hud-text` suppresses the HUD
  text and keeps sampling (check that `GUI_PERF_HUD_UPDATE` records vanish).
- **Ambient brightness:** `tools/bubble_particle_brightness_probe.py` isolates the ambient points (`--roundtrip` for the
  boost edges); Glow Brightness above 1x selects a variant program and 1x keeps the stock packs byte for byte.
