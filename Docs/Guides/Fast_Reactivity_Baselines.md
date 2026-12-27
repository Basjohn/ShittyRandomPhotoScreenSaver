# Reactivity Baselines: Fast, Durable Proof (native Vulkan only)

**To prove a change, read section 0.** The rest holds the rules behind it.

Decided by the operator on 30 Nov 2026 after the original local recording corpus was lost, the replacement corpus was
recorded, and `samesea_sustainedchallenge` exposed a large sustained-response / visual-smoothing gap that the existing
material had not exposed. This document owns the fast long-term reactivity baseline method. It deliberately keeps the
useful L/P/T/C split from `Native_Parity_And_Timing_Proof.md`, but removes repeated whole-song / every-variant / every-
backend work that cannot justify its cost.

The design goal is not "run less proof". It is **make each expensive run answer a distinct question once, keep the
ordinary development loop in seconds or a few minutes, and reserve broad proof for the end of an affected mode pass or
a true platform milestone**.

`Native_Parity_And_Timing_Proof.md` section 6 still owns the general rules: a moved hash is investigated before it is
re-captured, and re-baselining is the operator's ruling on one of two grounds (9.2). This document narrows how the
Visualizer recording corpus, warm windows, render branches and proof budgets are used.

---

## 0. Start here: proving a change

Which proof answers which question, the commands, and how to read the answer. The sections after it hold the rules.

### 0.1 Which proof

| Your change | Prove it with | Time |
| --- | --- | --- |
| Faster or tidier drawing, the look unchanged: a shader, a pass, culling, a new core module | The mode's pixel keys (0.2). Then before against after (0.3), where the keys do not show the case | 3 to 50 s a mode, all ten in 165 s; 1 to 2 minutes a passage |
| Logic, reactivity, settings, packing | One stored stretch that your change can break (0.4) | .5 to 2 minutes |
| A look changed on purpose, as the operator asked | Look at before and after; then take that feature's own keys again (0.2) | a minute |
| A mode's pass ends | Every stored stretch, once, by the lead (0.4, 1.1) | 1 to 20 minutes |
| Interface, tools, reports | Their tests. None of these | |

A picture proof says nothing about the reactions, a reaction proof nothing about the picture, and neither says anything
about speed or smoothness.

Every run that draws or replays goes through `python tools/run_turn.py --what "who: what" <command>`.

### 0.2 Pixel keys: is the picture still the picture?

Two pictures for each feature of each mode are stored as sums in `tools/baselines/pixels/<mode>.json`. The keys are
`bare` (all features off), one per feature (only that one on) and `all`.

```powershell
python tools/visualizer_replay/pixel_keys.py check extruded_bubble
python tools/visualizer_replay/pixel_keys.py check extruded_bubble --pictures DIR
python tools/visualizer_replay/pixel_keys.py take extruded_bubble --feature lanterns all --why "what the operator asked for"
```

| What changes | What is done, in the same commit |
| --- | --- |
| Nothing in the look: an optimisation, a new core module, a tidier shader | `check MODE` (3 to 15 s a mode, Waveform and Extruded Bubble 35, Concrete Rain 50; all ten in 165). It must say SAME |
| One feature's look, as asked for | `take MODE --feature NAME all --why "..."`, with the keys that stand under it; then `check MODE`: every other key must be as it was |
| A new feature | Its key in `FEATURES`, then `take` that key. The older ones hold it at its off value (11.2) and are not taken again |
| A feature goes | Its key out of `FEATURES`, `drop MODE --feature NAME`, then `take` of `all` |

| It says | It means | Do |
| --- | --- | --- |
| SAME | Those pictures are equal to the bit | Go on. Ask yourself whether your case is in them at all; if not, 0.3 |
| Only the key of the feature you were asked to change moved, with those under it and `all` | As wanted | Look at the pictures, take those keys, `check` again: every other one SAME |
| Any other key moved | Damage, until it is explained | Find it. Never take a key to make the check pass |
| Another card or driver | Rounding may differ | Draw the tree before your change on this card too (0.3) |

### 0.3 Before against after: a preset, any view, full size

```powershell
git worktree add --detach D:/Temp/Scratch/SRPSS/<name> <commit before the change>
python tools/visualizer_replay/same_pictures.py draw D:/Temp/Scratch/SRPSS/<label>/before --mode extruded_bubble --preset 1 --passage 20:50:36 --recording cindarellaman_heavy2 --tree D:/Temp/Scratch/SRPSS/<name>
python tools/visualizer_replay/same_pictures.py draw D:/Temp/Scratch/SRPSS/<label>/after  --mode extruded_bubble --preset 1 --passage 20:50:36 --recording cindarellaman_heavy2
python tools/visualizer_replay/same_pictures.py compare D:/Temp/Scratch/SRPSS/<label>/before D:/Temp/Scratch/SRPSS/<label>/after
```

1. **Choose the passage in which your change can show**, and a loud one beside a calm one.
2. **Open `sheet.jpg`** and see the thing you changed in it. SAME proves only what is in the pictures.
3. **Turn the view by its settings**: `<mode>_turn` (-1 to 1), `_tilt`, `_camera_fov`, `_camera_position`. The automatic
   turning does nothing here: two checks of 27 Dec believed in it and had looked from one side only.
4. **Make it fail once.** Break the thing on purpose, or switch it off, and see NOT THE SAME. A comparison that has
   never differed has proven nothing.
5. **A difference is read, not waved through.** `compare` names the place, the number of pixels and the size. Without an
   upscaler two runs of one tree are equal to the bit (but for Waveform's accepted speckle, 9), so any other
difference is yours. One level in a few pixels can come
   from sums added in another order; say so with the figure, and the lead decides.
6. **Under DLSS or FSR one start is not like the next.** Two starts of the same tree differ too, by more than most
   changes. Judge under `Native`; for an upscaler draw each side four times and see whether the new ones fall among the
   old ones.
7. The pictures are scratch (about 10 MB each at 4K): delete them, keep the commands and what `compare` said.

### 0.4 Stored reactions: does the music still do the same?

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
   The worked example is [below](#05-a-worked-example).
5. **For a draw that is left out:** 0.3, with it always on against as it is now. Equal pictures prove that it was empty.

What happens then:

| Found | Then |
| --- | --- |
| The reaction changed and nobody asked for it | The change is mended. The store stays |
| The reaction changed as the operator asked | On the operator's word the lead takes that mode again, naming the decision (9.2, 11.1) |
| Only the form changed, proven by step 4, and the change is worth having | The same, naming each form |
| The replay refuses: provenance, a newer feature | Read the reason; `--readmit-provenance` re-admits a store whose values are all identical |

A builder never takes a store again. They report the column, the member, the commit and the proof of step 4.

### 0.5 A worked example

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

### 0.6 Mistakes already made here

- A check was believed that never showed the case: the view had not turned, the exit code was hidden by a pipe
  (`| tail`; use `set -o pipefail`), the wrong tool had been started. Read the first lines of what a run says it is
  doing.
- A stored proof was called broken because it said CHANGED. It was right each time: something had moved.
- A key or store was wanted again to get past a red line. That deletes the only witness.
- A long run was split to get under a time limit, or a whole mode was replayed where one stretch would have told.

---

## 1. The four proof layers stay separate

A baseline is a stored fingerprint of accepted behavior. A later run of the same admitted input, settings and runtime
identity must reproduce it according to that layer's rule.

Everything in this guide uses the native core on **Vulkan**, the default backend. The Python Visualizer renderer is
retired. OpenGL is the fallback backend and is checked only by a change that can touch it; it is not duplicated in the
routine Vulkan baseline set.

| Layer | Question | Fast-baseline rule |
| --- | --- | --- |
| **L, logic/reactivity** | Did the music drive a different native state? | Per-input digests of record, settings, card, packed blocks and geometry. No rendering. Exact identity. |
| **P, pixels/fidelity** | Did a change that should leave the picture alone draw something different? | A few keyed sums a feature are stored (9). Where they do not reach, the tree before against the tree after, one mode, at most 30 s. |
| **T, timing/smoothness** | Was accepted state delivered and presented at the authored cadence? | Live-process cadence/freshness proof. Hashes do not substitute for it. |
| **C, cost** | Did the change alter GPU/CPU cost or headroom? | Targeted timing/cost runs only when the change can affect cost. |

A hash cannot prove timing, and timing cannot prove the right pixel. A visual smoothing defect may therefore need L,
P or T depending on where the root cause lives. The proof layer is chosen from the mechanism, not from the symptom's
name.

**The 5.5 s Studio replay remains a development smoke check, never acceptance proof.**

### 1.1 When each proof runs (the one owner of these triggers)

L is the stored proof of the reaction. Of the picture a few keyed sums are stored, and P compares two trees on the spot
(9). T and C are never answered by them: T runs when the change touches the render thread, uploads, synchronisation,
threads or scheduling; C runs when cost is claimed (an optimisation shows its gain). The runs are named by the tool's
own flags:

- **Canonical run:** the scoped compare of one admitted take or window (`--recording TAKE [--window NAME --role ROLE
  --run KEY] --store compare --layers L`, or `reactivity_plan --case NAME --execute`); the canonical take is
  the mode's fixed 60 s take (4.1). No acknowledgement flag is needed under an estimated 10 minutes.
- **`--full`:** the complete admitted set of one mode (`--stored --layers L`), required when the printed estimate is
  over 10 minutes or unknown.
- **`--milestone-reason TEXT`:** required with `--full` when the estimate is over 15 minutes for one mode; it records
  the milestone decision. A multi-mode run over 30 minutes needs the same lead/operator decision before it starts
  (14.2; the CLI takes one mode, so that limit is not enforced by the tool).

| Change | Layer | Run | When |
| --- | --- | --- | --- |
| Logic, reactivity, settings or packing edit inside one mode | L: the one take or window that can falsify it | Canonical run, scoped | Every edit of the pass; stop at the first differing input |
| Shader, resource or render edit that should leave the picture alone (an optimisation) | The mode's pixel keys; P, before against after, where they do not reach (9) | `pixel_keys.py check MODE`; P: one mode, at most 30 s | Once, when the change is finished |
| An edit meant to change the picture | The mode's pixel keys (9) | Looked at, before and after; then its own keys taken again, every other one unchanged | When it is finished, in the same commit |
| A known challenge regression (for example `samesea`) | The layer that owns it (4.2) | Canonical run, scoped to that window | Every edit that can reach it |
| Render thread, uploads, synchronisation, threads, scheduling | T (live process); no L, no P | Live cadence proof | When the change touches them |
| One mode's pass ends (its plan boxes pass, `Docs/Tasks/Performance.md` 8.8) | L: all admitted material, challenge windows and sentinels | `--stored --layers L`, with `--full` over 10 minutes | Once per mode pass, before the merge that closes it, on the module that merges; never after each build |
| Milestone: a Vulkan, Qt, driver or shader-compiler change; a native ABI or core packet change that reaches every mode; a shared DSP or reactivity owner with verified broad reach | L, every protected mode, one command per mode, and one real frame of each looked at | `--stored --layers L`, `--full`, and `--milestone-reason` over 15 minutes; `pixel_keys.py check` for all modes, two to three minutes | Once per milestone, never after every agent or build |
| A mode-local change | Never all modes | The scoped rows above | Always |
| A change that can touch the OpenGL fallback | The fallback API, explicitly | Scoped, `--apis opengl` | Only then; Vulkan is the routine backend |
| Sphere | None (intentionally unprotected, 8) | Refused | Never |

A new mode's first admission, and a port's own proof, follow 3, 4 and `Native_Parity_And_Timing_Proof.md` 3. A moved
hash is investigated at its first differing input or frame before anything else; replacing a reference is never a run
of this table: it is a re-baseline (9.2).

### 1.2 Growing the stores without recapturing them (operator, 19 Dec 2026)

The stores grow with the product: primitives, modes and optimisations keep landing, and an uplift is usually backported
to the existing modes (operator, 19 Dec).

- **L is the behaviour guard, and it grows by adding.** The named digests judge over their own names, so a new feature
  adds its own admitted sentinel, captured with its names, and nothing older is re-run. The refusal of a run that sets
  a newer feature to anything but off (11.2) keeps that safe.
- **P is a few keyed sums** (operator, 27 Dec; 9), kept up to date by the change that alters a look: only its feature's
  own keys are taken again. Whole takes are not stored.
- **Screenshots accept a look.** A change meant to alter pixels is judged on before/after 3x sheets of the named area
  over the operator's wallpapers.
- **L's branch set is pairwise** (decided 19 Dec, the operator asking for a middle ground): every value of every branch
  switch, and every pair of values of any two switches, appears in some run. Neon Lake's full product of 192 becomes 9
  runs (384 and 12 since rain, its eighth switch, 22 Dec), Extruded Spectrum's 24 becomes 6 (40 and 7 since the cast
  shadow, its fifth switch, 22 Dec).
- **The branch coverage contract (built 19 Dec).** `reactivity_settings.pairwise_rows` builds each set (a deterministic
  greedy pick, first row in product order that covers the most uncovered pairs) and
  `reactivity_store.uncovered_variants` judges it. For Neon Lake (`_neon_edges`: glow, sky, celestial body/rays, marks,
  lines, reflection, terrain origin: 9 runs) and Extruded Spectrum (`_es_edges`: smooth edges, bar fill, reflection,
  ghost, cast shadow, over the 38 classes that draw something: 7 runs) the contract is that every pair of values of any
  two switches that some drawable program variant holds is in the canonical or a sentinel run, which includes every
  value of every switch. It is not that every program variant (192 and 38) is reached. What it catches: a break that
  needs one switch, or two together (the whole of what a mix needs in practice: a pass that is skipped, bound or sorted
  wrongly under one setting or a pair). What it cannot catch: a break visible only when three or more switches are set
  together, which can pass. Reachability of every variant from settings is still proved, once, by the tests over the
  full product (`_neon_edges(True)`, `_es_edges(True)`), so a variant no setting reaches stays a failing test; only
  drawing every one is dropped. The other modes keep the exact contract (every material variant has a run). A change
  that makes a three-way interaction matter, or a new switch, extends the levels in `reactivity_settings` and the set
  follows; the tests check the pairwise property itself and fail when a run is removed.

---

## 2. The real-music corpus is local copyrighted input, never repository content

The schema-2 recordings contain full native PCM capture history (`float32-le-base64` samples and sample rate), not
merely non-reconstructable features. A `.jsonl` extension does not make that audio safe to distribute. Therefore:

- The actual `*.jsonl` recordings are **never committed, pushed, put in Git LFS, included in Godzip, attached to CI,
  or uploaded as evidence**.
- Git stores only non-reconstructable proof metadata: SHA-256 identities, byte counts, schema, input counts/duration,
  role tags, fixed window indices and the baseline hashes derived from the recordings.
- Response plots committed as proof must contain only derived/aggregate traces; they must never embed PCM samples or a
  reversible encoding of the recording.

### 2.1 Two physical copies, two different jobs

There are two local concepts:

1. **Protected master corpus**: an operator-owned directory **outside every Git checkout and worktree**. This is the
   recovery/source copy of every admitted recording. No agent cleanup, worktree retirement, repo script or recorder
   may delete, overwrite or rename an admitted master.
2. **Working corpus**: `logs/visualizer_recordings/` in the main checkout. Tools may read it and worktrees may receive
   convenient aliases/copies from it. It is replaceable from the protected master and is **not** itself the backup.

The exact absolute master path is machine-local and must not be an environment variable or a committed machine path.
Use one small git-ignored local configuration owned by the proof tooling, or an operator-selected path passed when the
master is first initialised. The committed manifest identifies content by hash, never by machine path.

### 2.2 Hardlinks are convenience, not protection

The 30 Nov junction failure is fixed by `tools/worktree_prepare.py`: a worktree must never receive a directory junction
or symlink to the recording folder. Individual hardlinks are safe against *deleting the worktree name*, but they are
still names for the same file data. Writing through a hardlink changes the main working file too.

Therefore:

- The protected master is **never hardlinked into an agent worktree**.
- Existing worktree hardlinks may remain for the disposable working corpus, but acceptance tools open admitted
  recordings read-only and never rewrite them.
- An admitted recording is immutable. The recorder refuses to overwrite its name. Re-recording uses a new staging
  file and an explicit admission/re-baseline decision.
- If practical on Windows, admitted working copies are marked read-only after admission. This is a guard, not the
  backup; the protected master remains authoritative.
- `worktree_prepare.py` must verify an admitted file's SHA-256 before exposing it to a proof run. A missing or changed
  recording is a hard stop, not an invitation to re-record it automatically.

### 2.3 Committed recording manifest

Add one committed manifest under `tools/baselines/reactivity/`, for example
`tools/baselines/reactivity/recordings.json`. For every admitted recording it records at least:

- stable local filename;
- SHA-256 and byte count;
- recording schema and duration/input count;
- capture date;
- semantic roles (`soft_acoustic`, `heavy`, `quiet_to_loud`, `dense_onsets`, `sustained_challenge`, etc.);
- the fixed accepted windows, stored as **input indices**, not guessed seconds;
- which modes/layers use each window;
- admission reason and, for a challenge recording, the regression or missing regime that justified promotion.

A baseline header repeats the exact recording SHA it used. If the manifest says one hash and disk contains another,
proof refuses before the first expensive frame.

A same-named recording with a different hash is **new material**, never silently accepted as the old recording.

---

## 3. Tier policy: new modes start high-risk

Every native Visualizer mode has a tier in `reactivity_store.TIERS`.

| Tier | Meaning | Modes now |
| --- | --- | --- |
| **1, high risk** | Complex simulation/reactivity with meaningful history or known late-song failure modes | Bubble, Extruded Bubble |
| **2, lower risk** | Simpler reaction/render path for which a lighter permanent fingerprint has proven sufficient | devcurve (Spline Curve), extruded_spectrum, oscilloscope, shockwave_grid (Neon Lake), spectrum, sphere, waveform_ribbon |

**A new mode starts Tier 1.** The agent adding it does not get to declare its own work low-risk. Demotion to Tier 2 is a
separate lead/operator decision after its behavior is accepted, its failure modes are understood, and at least one
complete baseline cycle shows what the lighter set can safely retain.

Moving an existing mode between tiers is recorded here with the reason.

---

## 4. Permanent proof material has three roles

The acceptance corpus is deterministic. Agents may choose any useful recording while reproducing or debugging a defect,
but they may not silently choose or substitute the permanent acceptance material.

### 4.1 Canonical full take

A canonical 60 s take catches slow adaptation, late-song drift and behavior that cannot be trusted to a short window.
It runs cold from input 0.

For **Tier 2**, `nightsolong_acousticsoft1` remains the default canonical full take. This is an empirical decision:
it has historically caught the most regressions. It is not replaced merely because another recording looks more
stressful on paper.

A mode may use a different fixed canonical take only after a recorded lead/operator decision showing that the alternate
material provides materially better coverage for that mode. An agent never chooses the canonical take afresh during a
proof run.

For **Tier 1**, the three full 60 s L takes remain:

- `human_heavy1` — sustained heavy;
- `nightsolong_acousticsoft1` — soft acoustic / historically high regression yield;
- `1985_loud1` — loud passage behavior.

Tier 1's full P take remains mode-specific and fixed. Bubble/Extruded Bubble may retain `human_heavy1` where its high
population/wake/ghost load is the strongest renderer stressor. This is not a universal rule for future modes.

### 4.2 Challenge windows

A challenge recording/window exists because it exposes a distinct failure regime that the canonical material did not.
It is a permanent regression oracle once promoted.

`samesea_sustainedchallenge.jsonl` is promoted as the first explicit **sustained-response / visual-smoothing challenge**
because it exposed a large smoothing gap on 30 Nov 2026.

Its exact challenge interval is not guessed in seconds. During the first implementation/capture:

1. locate the failure in the current recording;
2. choose the shortest window that contains the lead-in and enough sustained passage to make the defect unmistakable
   (normally about 6–10 s, but the evidence decides);
3. store the exact start input and length in the committed recording manifest;
4. never re-select that window on each run.

A challenge window may own different layers:

- **L challenge** when the defect changes the music-driven native state;
- **P challenge** when deterministic presentation/renderer state is what diverges;
- **T challenge** when the root cause is delivery freshness, dropped/repeated frames or real-time pacing.

If the current `samesea` defect proves presentation-side, it gets a short P challenge in addition to L. If it proves a
live cadence/freshness defect, add the corresponding T control rather than pretending offline P proves timing.

New challenge material is promoted only when one of these is true:

- it caught a real regression the existing set missed;
- it exercises a clearly identified state/lane absent from the current set;
- an accepted new mode introduces a new response regime that cannot be represented by the current material.

The promotion records the reason. An agent may **propose** a challenge take/window; it cannot silently add, replace or
remove one during acceptance.

### 4.3 Branch sentinels

The old proof set paid for full/half-song runs across alternate settings and renderer variants. Deleting that coverage
entirely would lower the bar; keeping the old duration would waste hours.

Instead, every materially distinct discrete logic/render branch gets a **short deterministic sentinel**:

- usually 2–8 s of an already-warm recording;
- L only if the branch changes logic/packing but not pixels;
- P when the branch changes shader/program/resource/render behavior;
- both only when both are genuinely different.

The sentinel is fixed to one accepted settings fixture and one fixed window. It proves "this branch still exists and
still produces the accepted result"; it is not another song-quality evaluation.

Existing Extruded Bubble alternate coverage that was previously represented by long runs (variant B and the discrete
Light Type / Emission Geometry / Lighting Coverage offers) must become sentinels rather than disappearing. Equivalent
future discrete branches follow the same rule.

Where the native mode exposes a stable program/variant identity, the tooling should verify that the declared sentinels
collectively cover every materially distinct admitted variant. Unknown/uncovered variants fail closed instead of being
silently ignored.

---

## 5. Current recording roles

The local corpus re-recorded on 30 Nov includes at least:

- `1985_loud1`
- `anything_mixed2`
- `cindarellaman_heavy2`
- `dontyouseemetrying_mixed`
- `growingpains_triplehitbeat`
- `human_heavy1`
- `nightsolong_acousticsoft1`
- `ragdoll_quiet_intro_loud_end1`
- `samesea_sustainedchallenge`

The exact admitted set is the committed manifest, not this prose list.

### Tier 1 permanent L material

- Full 60 s: `human_heavy1`, `nightsolong_acousticsoft1`, `1985_loud1`.
- Warm 8 s regime windows: `ragdoll_quiet_intro_loud_end1`, `anything_mixed2`,
  `cindarellaman_heavy2`, `dontyouseemetrying_mixed`, `growingpains_triplehitbeat`.
- `samesea_sustainedchallenge`: the fixed sustained-response challenge window for modes to which it applies.

### Tier 2 permanent L material

- Full 60 s canonical take: `nightsolong_acousticsoft1` by default.
- Warm fixed windows:
  - `human_heavy1` — sustained loud passage;
  - `ragdoll_quiet_intro_loud_end1` — quiet-to-loud transition;
  - `anything_mixed2` — dense onset passage;
  - `samesea_sustainedchallenge` — sustained-response challenge for modes with relevant smoothing/history.

A mode may omit a challenge tag that truly cannot exercise it, but that applicability is recorded in the manifest/
mode baseline definition, not decided ad hoc at run time.

---

## 6. Window selection uses the mode's real response lanes, not a generic bass oracle

The earlier proposal chose clip positions from RMS dBFS, 30–150 Hz energy and spectral flux. Those are useful music
features, but they are not a universal authority for SRPSS. A bass-heavy candidate can be the wrong challenge for a
mode whose meaningful behavior is driven by vocals/mids, sustained energy, a mode-specific event lane or a particular
adaptive state.

Use this rule instead:

1. **Existing demonstrated regression wins.** If a window caught a real defect (`samesea`), freeze that exact window.
2. Otherwise use the mode's actual consumed lanes/state plus the generic music envelope to propose candidates.
3. Select once for coverage: sustained response, quiet→loud, transient density, vocal/mid activity where relevant,
   silence/near-silence, passage intensity or another mode-specific driver.
4. Store the result as input indices in the manifest/baseline definition.
5. Never re-select the window because a later agent or algorithm finds a different "interesting" part of the song.

The generic music envelope remains a helper and diagnostic view, not the proof oracle.

**Oscilloscope L windows, selected once on 1 Dec:** three verified original-input CPU response captures with the
frozen Oscilloscope fixture each cover 5455 inputs. The decision uses the native record's consumed lanes, not a bass
or audible-label oracle. The 90-input response buckets select six complete, drawn buckets per window; ties select
the earliest input. These mode-local names replace only Oscilloscope's membership in the shared pending windows,
leaving other modes' bounds unselected.

| Recording | Fixed inputs, exclusive end | Consumed-state criterion |
| --- | --- | --- |
| `anything_mixed2` | [810,1350) | Maximum sum of within-bucket `u_widen` ranges after input 90; width directly carries the mode's onset flare. This is coarse flare excursion, not an onset count. |
| `human_heavy1` | [4500,5040) | Maximum six-bucket mean `u_bright`, with at least 90 original prefix inputs. |
| `ragdoll_quiet_intro_loud_end1` | [0,540) | Maximum last-three minus first-three bucket mean `u_bright`, including input zero. There is no earlier state or artificial warm-up; this preserves the recording's real cold-start response rise. |

All selected inputs draw a beam; segment minima are 6128, 6128 and 383 respectively. Other consumed lanes
(`u_hot`, bloom strength and width/brightness) are retained in the selection receipt. The rise selection does not
certify audible quietness, and the aggregate variation does not count musical onsets. Evidence is under
`.artifacts/evidence/native_core/fast_proof/20261201_osc_regime_selection/`, with original SHA verification,
fixture identity, exact timestamps and `selection_proposal_revised.json`. Do not reselect after a behavior change;
intentional reading replacement follows 11.1 with these same bounds.

---

## 7. Warm state is mandatory for windows

A window's state depends on everything before it: running presence, passage intensity, transient thresholds, AGC,
mode-local smoothing/history, Bubble population/wakes/ghosts, Extruded Bubble chains/drift and future stateful modes.

Therefore:

- **L windows:** run logic from input 0 with the fixed acceptance configuration; begin comparing/hashing only at the
  fixed window start.
- **P challenge/branch windows:** run the same 4K renderer from input 0 when renderer/GPU history can matter. Do not
  cold-start the renderer at the challenge input. To save cost, readback/hash only the accepted P window.
- **T windows:** the live route must enter the window with the same warm playback/source state required by the defect.
- The canonical 60 s take runs cold from input 0 and is split/reportable by early/late halves where useful.

This distinction is critical: "short proof window" means short **comparison/readback**, not fake cold state.

Dynamic Floor remains off in the frozen baseline fixtures unless a separate challenge explicitly exists for it.
Preserve the current shared pipeline and its full history during proof; do not retune it to make a baseline pass.
`Visualizer_Reactivity_Authoring.md` §2B still forbids learned response gain and permits followers/event-admission
history. A hash pass does not accept an existing authoring violation or authorise new adaptive gain.

---

## 8. Frozen settings are acceptance fixtures, not presets

**Acceptance quality is High only (operator, 1 Dec).** This applies to every mode's L/P material and program
coverage. Balanced and Performance are outside this proof scope; no extra captures are required for them and
non-High acceptance selections refuse. Product quality support remains intact. The small CPU transport tests for
all product tiers check the presentation boundary; they are not acceptance captures. Mode-authored branches such
as Smooth Edges still need their relevant coverage within High. Tier 1/2 above describes proof risk and material
volume, independently of this fixed rendering-quality scope.

Presets are authored, mutable product content and are not regression oracles.

Tier 1 currently seeds its frozen values from accepted authored presets. Once copied, those values become **reactivity
acceptance fixtures**. The baseline never reads the source preset again.

Keep provenance such as "seeded from Going Down / Night Water on 30 Nov" if useful, but do not teach future tooling that
the preset itself is the baseline. New fixture filenames should use acceptance-fixture language rather than preset
identity. Existing historically named files may be migrated once rather than creating compatibility churn during every
proof run.

Tier 2 may retain the stable code-defined fingerprint configuration (`owner_render_parity.VARIANTS["a"]`) where it
continues to exercise the admitted ranges. Its digest is stored with the set.

**Sphere is a placeholder, intentionally unprotected (operator, 1 Dec), until its admission is built; the operator
ordered it on 25 Dec ([task](../Tasks/NativeModes.md#sphere-proof)).** Its reactivity was poor then and needed no
regression baseline. Until that task is done, leave its proposed material unadmitted; skip response selection, branch
proof and replacement captures. The inventory must report this deferral and acceptance execution must refuse rather than
imply protection. Sphere does not block completion of the other modes' proofing. Existing geometry/fullscreen checks
remain valid separate functional evidence; establish useful reactivity before later admitting its readings.

A change to an acceptance fixture is an explicit re-baseline decision.

Current Tier 1 fixtures: `tools/baselines/reactivity/settings/bubble_tier1_fixture.json` and
`extruded_bubble_tier1_fixture.json`, re-baselined 30 Nov (operator) on the operator's own settings after the smoothing
work (Extra Calm 1, Decay .8, small smoothing at least .5); each carries its provenance in `acceptance_fixture`.
Oscilloscope (Tier 2) uses `oscilloscope_tier2_fixture.json`, seeded from Cobalt Terminal (Preset 5) on 30 Nov
(operator), in place of the code-defined variant a.

Discrete settings that select a materially different logic/render branch are covered by branch sentinels (section 4.3),
not by multiplying every full-song run.

---

## 9. Pixels: a few keyed sums, and before against after

Decided by the operator on 27 Dec 2026: every mode with no suspected fault in its picture keeps a small proof of it,
"small, tight, with keys in them so they can be additive or subtractively adjusted by features later", hashed, and cheap
to prove again. A mode whose fault is closed joins them. What went on 26 Dec was whole takes, frame by frame, that
nobody kept up to date; that does not come back.

**What is kept** (`tools/visualizer_replay/pixel_keys.py`; `tools/baselines/pixels/<mode>.json`, 5 to 21 kB each). Two
pictures at 1920x1080 for each key, drawn from the frozen settings of the mode's reactivity proof and from recorded
music, over a mid grey, on which a shadow shows. Of a picture only the sums of its 32 parts are stored, so a difference
says where it is. The keys: `bare` (every feature off), one per feature (that one on, with what it stands under: clouds
need a sky) and `all` (the frozen settings as they are).

What is done when something changes: [0.2](#02-pixel-keys-is-the-picture-still-the-picture).

- **A key that moved though its feature was not touched is damage** until it is explained. It is never taken again to
  make the check pass.
- `tests/test_pixel_keys.py` draws nothing. It fails when a mode's shaders or the core's ABI are not those its proof was
  last held against, when a switch with settings of its own has no key, and when a key shows nothing. So a proof cannot
  fall behind unseen, which is what the old ones did.
- The pictures are looked at before a key is taken (`--pictures DIR`): a sum protects whatever is in the picture.
- Another card or driver may round otherwise. The check then names both, and the tree before the change is drawn on the
  new one to tell them apart.
- Concrete Rain has no frozen settings of a reactivity proof, so its store keeps its own (`own`), and a new default
  moves nothing. Each of its keys waits for a finished street, hence the 50 s. Its keys stand still: a view that moves
  is held by its tests.
- Frozen settings can make a poor picture: Waveform's burn its ribbons white, and white hides whatever moves in them.
  Such a mode wears a quieter look in every key (`LOOK`). Look for it whenever keys are first taken: a key protects only
  what can be seen in it. Waveform's smoke has none, because it grows from picture to picture and these are drawn alone.
- Extruded Bubble has 19 keys; its `bare` is still, dark water. The frozen settings draw the traced glass, and
  `clear_glass` the other. Every ice key holds the ice's other parts at none, so each part is seen alone; `near_layer`
  has a wide lens and great bubbles, or nothing would stand before the sharp plane.
- Every mode has its keys since 27 Dec. The weakest: Neon Lake's nebula and star glow, which few pixels show, and
  Extruded Bubble's `clear_glass`, a soft change over the whole of each bubble. Two looks are stored with a fault that
  is a question to the operator in [the side defects](../Tasks/SideDefects.md): the stepped edge of a ribbon's sheet and
  the stepped inner ring of a near bubble. A yes to one of them takes only its own keys again.

**Before against after** is the closer look for a change that puts pixels at risk where the keys do not reach: another
size, a longer passage, a mode without keys. A P that differs from an older run is no finding.



**When.** Only for a change that is meant to leave the picture alone and touches what draws: a shader, a pass, a target,
a buffer, culling, the order of drawing, in a mode or in the core. Everything else has none:
- a change meant to alter the picture is looked at (before and after at 3x, over the operator's wallpapers);
- logic, settings, packing: L;
- interface, tools, reports, a core change that draws nothing: their tests;
- a new core module: the lead draws real frames and looks at them. That is no comparison.

**How.** Both trees draw the same passages of recorded music, on one machine in one sitting, and are compared piece by
piece: `same_pictures.py`, for any preset, view and size ([the
steps](#03-before-against-after-a-preset-any-view-full-size)). A change in the core that needs its stage controls uses
`owner_render_parity.py --native --native-only --api vulkan --mode M --recording TAKE --seconds 30 --runs M [--against
BEFORE/native_render_parity.json] --out DIR` ([how much](Native_Parity_And_Timing_Proof.md#3-how-much-to-run)); about 80
s a run on Neon Lake.
- One mode, the one the change can reach; one take of at most 30 s, the part where the changed thing is on the screen.
- Once when the change is finished, not after every edit. While working, one still is enough.
- Every frame is equal, or the difference is explained and shown. Accepted speckle (Waveform: one level at two pixels of
  single frames, about one play in four) is not a difference and is not chased.
- The outputs are scratch and are deleted once the figure stands in the commit or on the plan page.

Sections 10, 14.2, 17 D and 18 still describe the code that stored them. It goes with the old stage's reference code
([the plan](../../Current_Plan.md), the core's line); until then it refuses to work on the repository's store.

### 9.2 Re-baselining: its two grounds, who decides, what is recorded (the one owner of this rule)

Re-baselining, replacing a stored L reference with `--store capture`, is a rare event (operator, 11 Dec). Every other
document points here.

**The first ground** is a proven fault in the measurement itself: a harness fault made the stored reference wrong while
the product was right. It is fixed at its owner first, and the first difference is attributed to it.

**The second ground** is that what is recorded has changed while the reaction has not, or has changed as the operator
wanted. The store is replayed on the tree it was captured from, the columns that moved are named, and the operator rules
that today's state is the good one (25 Dec: clocks in whole ticks, a ribbon divided finer, a cast shadow; 27 Dec, of a
layer that is left out while empty: "stored proofs do get changed on genuinely valuable changes that do not not destroy
reactivity of the whole scene and it sounds like this is the case"). Then that
mode alone is captured, as small as its admitted material.

Nothing else is a ground: not a moved hash from a change meant to be faster; not a failure nobody has attributed; not a
new mode, window or sentinel (that is admission, 2.3 and 4); not a driver, Qt or ABI change (a compare is permitted
across those, 11); not a feature added after the capture (the check leaves it out, 11.2); not a run that is
inconvenient. 11.1 opens only on the operator's ruling on one of the two grounds.

**Who decides:** the operator. The lead brings the evidence and runs the capture only on that ruling. An agent never
decides, proposes a capture as its own step, or starts one (15).

**What is recorded:** the operator's ruling with its date; the capture's `--reason` naming the fault, its fixing
commit or ABI, and this section; the passing L compare receipts; the failing compare's evidence, kept; the old
references, preserved first (11.1 step 2); the one compare against the published files (11.1 steps 3-4); and the
changed reference files with their evidence in the commit (11.1 step 5). The procedure itself is 11.1.

**Waveform re-captured (22 Dec 2026, the operator's order).** Its L and P stores, all six runs, are of main at
`6e8aa010b` with the module at `11981d8ff` (ABI 86), captured once and compared once, both passing. What had moved since
the old ones is known and was looked at column by column before the capture: the camera and its framing (the axial
projection, a genuine fix), each ribbon's constant offset, the floor's lift, and which rows the view culls. The
settings, the glow, the tone, the strands and the clocks were the same, and a pulse's share moved by 0.021 at most.
Evidence `.artifacts/evidence/visualizers/waveform_ribbon/reactivity_rebaseline/20261222_before/`, `_capture/`,
`_compare/`.

**Neon Lake re-captured (22 Dec 2026, the same order).** Its L and P stores, all thirteen runs, are of main at
`1504314d7` with the module at ABI 87, captured once and compared once, both passing. What had moved: P by intent (rain,
Rainfall Echo, Crescent Gap's Moon and beams, the water's answer to light), L by nothing that reacts. Its one difference
was the tool's: the sky map's compute block was digested whole, so three added members at zero read as a change.
Compute blocks are now digested by member (`_neon_layouts`), and the old L then passed on the old tree in all thirteen.
Evidence `.artifacts/evidence/visualizers/shockwave_grid/reactivity_rebaseline/20261222_capture_crescent_gap/`,
`20261222_compare_crescent_gap/`.

**Three L stores re-captured (25 and 26 Dec 2026, the operator's ruling that today's reactions are the good states).**
Extruded Spectrum (11 runs), Neon Lake (13) and Waveform (6), each captured once and compared once, all the same. What
had moved was traced first and is no reaction: clocks in whole ticks, a ribbon divided finer, the cast shadow ([each
cause](../Tasks/SideDefects.md#stored-proofs)). Their P stores are the older ones and were not compared.

**Why Extruded Spectrum had to wait (23 Dec 2026; its L store is taken again, above).** Its cast shadow (22 Dec) gave
the option a picture. The frozen fixture has had it on since 1 Dec, when nothing drew it, so the canonical window (and
the three L windows' own records) now holds a shadow its stored proof does not: a compare there differs by that. Three
branch runs carry it by name and have no stored proof (`es_smooth0_opaque_reflection0_ghost1_shadow1`,
`es_smooth0_translucent_reflection1_ghost1_shadow1`, `es_smooth1_opaque_reflection1_ghost0_shadow1`), nor has
`es_smooth0_opaque_reflection0_ghost0`; the stored `es_smooth0_opaque_reflection0_ghost1`,
`es_smooth0_translucent_reflection1_ghost1` and `es_smooth1_opaque_reflection1_ghost0` are asked for no more. The other
three keep their key and draw no shadow.

**Extruded Bubble re-captured (22 Dec 2026, the same order).** Its L and P stores, all thirteen runs, are of
`b084707ab` with the module at ABI 87, captured once and compared once, both passing. What had moved: L only by the
retired Specks setting, whose names left the values and the blocks (with them put back at zero the old L passed in all
thirteen runs); P by intent (glass now covers the glow behind it once, most visible in large bubbles before bright
water). Evidence `.artifacts/evidence/visualizers/extruded_bubble/reactivity_rebaseline/20261222_blocks/`,
`_pixels_cause/`, `_capture_glow/`, `_compare_glow/`.

**Waveform references draw at full rate (18 Dec 2026).** The 3D Quality toggle `scene3d.waveform_ribbon_vrs` (Auto:
On) shades Waveform's floor at a coarse rate on Vulkan where the device supports it (Performance 8.V). A coarse
rate is lossy and the device's, so the references and every replay draw the toggle's other program, VRS off
(`reactivity_store._waveform_variants`; a delivery recorded before the toggle reads as full rate). The frame's
parameters gained `scene3d_vrs`; whether Waveform's L covers them is checked at its rebaseline, already due above.

---

## 10. P readback cost: preserve coverage, reduce transport

Current full 4K CPU readback is intentionally expensive: roughly 32 MB per frame, every frame, across a 60 s sequence.
The immediate plan keeps that as the end-of-pass oracle rather than weakening it to sparse frame sampling.

The long-term tooling improvement is **diagnostic GPU-side reduction**, not fewer proof frames:

1. render the exact normal 4K frame;
2. compute deterministic per-tile hashes/reductions in a diagnostic-only GPU pass;
3. read back the small tile-hash buffer rather than the whole color image;
4. combine/store the frame identity on CPU;
5. on mismatch, re-render/capture the first differing frame/tiles as ordinary pixels for diagnosis.

The hash path must have negative controls that deliberately change:

- one pixel;
- one small region;
- a broad/full-frame region;

and all must fail. Until this is proven, the existing full readback remains authoritative.

**Do not delay the baseline redesign waiting for GPU-side hashing.** The present full readback is acceptable once per
affected mode pass; it is unacceptable as an inner-loop operation after every edit.

---

## 11. Stored set and provenance

Comparison identity is material-local: the admitted recording metadata, selected window declaration projected to
this mode, and exact selected material must be bound along with fixture, effective settings/presentation and native
module identity. Preserve the whole manifest's SHA as report-level audit metadata. Adding another mode's unrelated
window must not invalidate an unchanged mode's reading. Selected bounds/layers or recording identity changes still
refuse before replay. This corrects the earlier whole-manifest binding before permanent replacement sets are made;
no legacy hash acceptance is introduced. It permits per-mode admission without repeatedly recapturing other modes.

The settings identity (`settings_sha256`) hashes the presentation and only the Visualizer keys the mode reads: its own,
its profile lenders' and the shared ones (`visualizer_mode_registry.filter_mode_read_settings`, the one owner). Another
mode's key, whether a new default or one a frozen fixture predates, never moves it. Before 19 Dec 2026 it hashed every
key, so the Visualizer migration change of that day (every migration now runs where a fixture is loaded, filling other
modes' defaults) refused Oscilloscope's and Bubble's stores. A change of identity definition is carried by
`--store compare --readmit-provenance` (L and P stores, `--stored`, no value re-captured): a run holding the earlier
definition's identity is rewritten without a replay; one differing in the settings identity alone is replayed and must
be IDENTICAL; any other difference or digest refuses the whole store and nothing is written. It publishes through the
capture's staged transaction and interruption marker. 19 Dec 2026: Bubble's and Oscilloscope's stores already held the
new definition's identity; every other mode's 16 stores were rewritten without a replay. 20 Dec 2026: the identity also
hashes the keys of another slice a mode's activation borrows (`get_borrowed_setting_keys`: Spectrum's transient mix and
analysis split); `legacy` is now the 19 Dec definition without them, so DevCurve's, Neon Lake's and Waveform Ribbon's
stores (whose fixtures hold those keys) were rewritten without a replay and every other store was already current. **An
identity change is never a re-baseline:** it goes through this re-admission, and new material or named digests are added
to a store without re-capturing what it holds; only a change of what a stored run captured needs a capture.

On a successful staged capture, each published layer/backend retires keys outside that mode's current declared
material for the layer. A scoped capture preserves other currently declared entries; failed captures and comparisons
never migrate the store. The capture report and log identify removed keys. Publication remains protected by the
existing interruption marker and concurrent-writer check; removal occurs only inside the staged transaction.
Freeze the mode's material declarations and their material-local manifest identities before capture; refuse before
publication if those identities change, or if a selected staged entry does not carry the frozen provenance.
An unrelated mode's window change does not invalidate this capture.

A stored set remains one compressed file per mode/layer/backend under `tools/baselines/reactivity/`. It is not shipped.
Its header records enough to prove that the comparison itself is valid before spending time rendering:

- mode, tier, capture reason/date;
- recording manifest version/digest;
- for each used take/window: filename, recording SHA-256, input count/duration, fixed start input and length, and role
  (`canonical`, `challenge:<name>`, `branch:<name>`);
- acceptance-fixture identity and SHA-256;
- discrete branch/variant identity where applicable;
- native module ABI, source commit and pyd SHA-256;
- the names each run's settings, card and blocks digests cover, and its variant parts (11.2);
- the Visualizer keys each run drew from (`settings_keys`, 11.2);
- Vulkan driver, GPU and Qt version for P;
- measured wall time per component so future runs can estimate themselves before starting.

### Preflight before any expensive work

A compare refuses before the first frame if:

- a required recording is missing;
- its SHA/size/schema differs from the manifest;
- the acceptance fixture differs;
- a required challenge/sentinel window is undefined;
- the module/runtime identity is incompatible with the stored set;
- a requested render branch is not actually judged by that set.

Qt patch releases within the same major/minor version do not invalidate P's expected pixels: compare them and report
actual changes, retaining the reference's original runtime metadata. Driver version, its pipeline-cache UUID and Vulkan
API version, Windows version, and module ABI changes also permit comparison. These are durable behavioral references:
compare actual records and pixels, preserving original metadata separately from current context. Physical device,
backend, Qt major/minor and unknown identity fields remain checked. Each reference's module and runtime ABI must agree;
the current module and probe ABI must agree, and the current runtime must remain exact before and after rendering. The
comparison receipt records original and current runtime and OS context. New captures record OS context separately;
historical OS context may be unknown.
Other incompatible runtime changes require a decision. L remains meaningful because it is not a driver render result.

A re-baseline is explicit (`capture` + reason), never the automatic response to a mismatch; its ground and who rules are
9.2.

### 11.1 Replacing readings after an intentional reactivity change

This is the procedure only. Whether a replacement may happen at all, and who rules, is 9.2.

The readings are the stored L/P references, not the local audio or its manifest. Replace only references affected
by the accepted change. A smoothing/response change normally affects L and P; a shader-only change normally affects
P. A timing claim still needs the appropriate T evidence and capture-health receipt; new hashes cannot certify it.

1. **Record the decision first.** State the intended before/after response, owning setting/mechanism, affected
   mode/material/layers and the decision or implementation commit. Reproduce and retain the old-reference failure
   on that material, including its first differing input and any scoped response/T evidence. A mismatched reference
   or newly uncovered branch is investigated before it becomes a replacement candidate.
2. **Preserve the old reference.** Checkpoint tracked reference files and their provenance before replacement. If a
   temporary reference is untracked, retain its exact file and report in a separately named evidence/scratch folder.
   Keep the admitted audio and fixed windows unchanged. Changing a fixture, take or window is a separate explicit
   admission decision; do not move the challenge to make the new response pass.
3. **Capture the selected replacement.** Use the same explicit mode/take/window/role/run selectors used to reproduce
   the failure, `--store capture`, the affected `--layers`, and a concrete `--reason`. Select Vulkan for routine P.
   Capture preflight verifies corpus/fixture/module/runtime identity. P repeats automatically and refuses pixel
   nondeterminism. The invocation stages its selected L/P writes and publishes only after every selected run passes;
   a failed candidate leaves the prior selected references intact. No command silently captures after a compare fails.
4. **Compare once against the published files.** Repeat those selectors with `--store compare` and the same layers/API.
   Check the report's final reference paths, complete input/window counts and provenance. A temporary
   `--store-dir DIR` remains temporary; it does not admit itself into the repository's permanent store.
5. **Land the reviewed result.** Commit the intended code/fixture decision, changed compressed reference files and
   the concise evidence/reason together or as linked narrow checkpoints. Refresh the mode's admission checklist and
   remove completed work from `Current_Plan.md`. Keep raw failure evidence. Run a complete `--stored` one-mode set
   only at the mode's end-of-pass admission gate; reserve broader sweeps for changes that can affect multiple modes.

For example, after an explicit Oscilloscope response decision, replacing its canonical take uses:

```powershell
python -m tools.visualizer_replay.native_record_identity --mode oscilloscope --recording nightsolong_acousticsoft1 --store capture --layers L P --apis vulkan --reason "Accepted response change: DECISION_OR_COMMIT; describe the intended difference" --out .artifacts/evidence/native_core/fast_proof/osc_replacement_capture
python -m tools.visualizer_replay.native_record_identity --mode oscilloscope --recording nightsolong_acousticsoft1 --store compare --layers L P --apis vulkan --out .artifacts/evidence/native_core/fast_proof/osc_replacement_compare
```

Add `--window NAME --role ROLE --run SUFFIX` only when that exact material is declared and affected. Do not combine
these selectors with `--stored`; that selector explicitly means the complete admitted material for one mode.
Unsupported P presentation policies refuse before rendering and must be proved before replacement. This procedure
documents future intentional changes; it does not authorize replacing an unexplained mismatch or claim that the
current replacement set has already been admitted.

### 11.2 Features newer than a capture (the one owner of this rule)

A capture judges what existed when it was taken. A setting, a uniform block member, a card key or a program variant part
added after it is not in it, so the check leaves that feature out instead of calling the run changed (operator, 18 Dec
2026). Without this, every feature a mode gains moves its settings, card and blocks digests from the first input, even
with the feature off. The check then says "changed" for a run whose reactivity is the captured one, and stops answering
the question it exists for.

**Built 18 Dec** (`tools/visualizer_replay/native_record_identity.py`, `NativeDigests`: a capture names what it digests;
`--store capture --convert` converts a capture stored before names); the refusal of a newer feature that is not off and
the proof's binding to the replay **built 20 Dec**. Tests: `tests/test_reactivity_named_digests.py`.

- **A capture names what it digested.** Beside its digests, each stored run records the settings keys, each block's
  members, the card keys and the number of program variant parts it covered. The settings, card and blocks columns are
  digested by name over exactly those names: a block by its members' values, not its packed bytes, so a member added
  anywhere in the layout moves nothing. The record (the music-driven state the core is given) is digested the same way,
  by its members' values over the capture's member names: a feature that adds state adds record members too. A name the
  capture holds that the run lacks (removed or renamed) still makes the column differ. Variant parts are only ever
  appended, so the capture's parts are a prefix of the run's.
- **The run holds newer features off.** A setting the capture does not name takes its off value: the `off` of its
  `Needs`, else its canonical default. A run that sets a newer feature to anything else is refused before replay,
  because the capture cannot judge what that feature does. The geometry column, the drift's arena writes, carries no
  names and is compared whole. The digested names are the core's (uniforms, card keys), not settings, so the refusal
  works on the Visualizer keys: each captured run records the keys it drew from (`settings_keys`: its fixture over the
  canonical defaults, a key the fixture predates at its default, only the keys the mode reads; `run_settings`). A key a
  run draws that its capture's list lacks is newer. Runs captured before the field read the record of 20 Dec 2026
  (`tools/baselines/reactivity/settings_keys_20261220.json`, the keys every mode read then, the stores having been
  captured on 19 Dec; never rewritten, a re-captured run records its own). A compare, a conversion and the provenance
  re-admission's replay check every selected run before any replay (`refuse_newer_features`). The refusal names the
  material key, each feature with its value and off value, and the capture's date. A newer feature at off replays, its
  names left out (`left_out`).
- **The generated run moves only what it was admitted with.** Extruded Bubble's variant b moves every control of the
  mode, so each new setting once made it a run its capture could not judge. It moves the keys of the 20 Dec record and
  leaves a newer one off (`reactivity_settings.admitted_settings_keys`, 22 Dec).
- **A newer feature gets its own proof by admission.** Its sentinel or window is admitted (2.3 and 4) and captured with
  its names. The older captures are never re-taken to include it; that would be a re-baseline, and a new feature is not
  a ground for one (9.2).
- **Captures stored before names (format 1)** hold digests only. Until they are converted, a check against one judges
  the geometry column and, where the record's layout is unchanged since the capture, the record column (the stored
  response view's layout fingerprint and schema id equal today's), with every newer feature held off. The settings, card
  and blocks columns, and a record whose layout has gained or lost members, are reported as not judged. Since the
  re-baseline of 19 December 2026 no stored capture is format 1: every mode's runs name what they digest. A check with
  no column left to judge says NOTHING JUDGED, never identical.
- **Converting them is the operator's call, at a re-baseline.** Re-running every capture is system-intensive and slow,
  so it waits for the operator, who orders one only after using the new settings for some time (18 Dec 2026: not before
  the current miscellaneous tasks are done and look right, or one or two more primitives have landed). At that point
  each run converts (`--store capture --stored --layers L --convert`, with `--backend opengl` for a store drawn under
  OpenGL): it is replayed once and re-stored named only where every column the old capture judges is identical at every
  input, or, where it judges none, `--proof` names a passing P compare of the same material; a run that cannot convert
  keeps its stored digests and is reported. The proof is bound to the replay: its report's P compare must have run on
  the conversion's own module (ABI, commit, pyd SHA-256), runtime identity (backend, device and driver, Qt, module ABI)
  and OS, as its `module_context` and `runtime_context` record them (the conversion probes its runtime for this). A
  proof from another, or one recording neither, is refused before the replay, naming each differing field with both
  values (`proof_identity_problem`). The old file is kept beside its evidence. A store drawn under another
  graphics API than the run's is replaced only by a capture of every run of that file's layer (`--replace-backend`; the
  old file kept as `*.before.json.xz`), judged per file, so a P-only re-baseline replaces the P files. 19 Dec 2026
  (operator's standing order): every format-1 capture converted (33 of 33), then every store captured on Vulkan and
  proven against the OpenGL-made one (the old files and the proof in
  `.artifacts/evidence/visualizers/<mode>/reactivity_rebaseline/20261219_*`).

---

## 12. What this catches, and what it deliberately does not claim

### Caught

- lost/dead/pinned reactivity that changes native state (L);
- adaptive breathing/rescaling drift over the full canonical takes (L);
- sustained-response/smoothing regressions represented by fixed challenge windows (L and/or P/T according to owner);
- renderer/shader/alpha/geometry changes in the canonical P take (P);
- discrete render/settings branch regressions through sentinels (L/P);
- one-frame deterministic pixel changes inside every hashed P frame (P);
- a recording accidentally replaced with a new capture (manifest preflight).

### Not caught by L/P alone

- dropped/repeated frames, cadence jitter, source freshness and real-time delivery stalls: **T** owns those;
- a defect already accepted into the baseline;
- an unrepresented settings branch: the sentinel coverage check must expose this rather than pretending the canonical
  fixture covers it;
- a feature added after the capture, until its own sentinel or window is admitted (11.2);
- OpenGL fallback regressions unless the change can touch OpenGL and an explicit fallback proof is run.

A failed hash means **changed**, not **bad**. Diagnose the first difference; do not regenerate the baseline merely
because the new code is intended to be faster or architecturally different.

### Native timing identity and capture coverage

Raw native events 84/85 identify a Qt render cycle. The ABI 56 source candidate retains the admitted packet head
beside its record only under an explicit default-off tracing policy, then latches that stamp at a successful draw.
A bounded per-bind publication map resolves sequence plus full activation identity to immutable logical revision
and time. New companions 86/87 join that actual draw to its same-cycle swap; raw counters and event meanings stay
unchanged, including retained-frame fades after unbind. A single draw and matching snapshot counter are required.
The latest GUI snapshot and reader watermark never substitute for an unresolved drawn identity.

Source/fake controls cover coalescing, old admitted records, refused/warm/no draw, multi-draw ambiguity, bind/full
activation fences, eviction/conflicting provenance, enable/disable epochs, draw-without-swap, unrelated/duplicate
swaps, and counter races. Two TerraHigh audit findings are corrected: preserve raw health-counter detection when
identity tracking is disabled, and never infer capture completeness from matching observed companions. The final
focused candidate run passes 129 checks. ABI 56 GitHub run 46493905531 built checkpoint `006582add` and validated
48 files before deployment (pyd SHA-256 `cfc110433d49dd28a803f507fff9196f4f75ab70d4349be7dc52c8d7638b479a`).
Actual hidden Vulkan proof passes 133 checks across Oscilloscope's generic source (14 frames) and Spectrum's
separate source (13 frames): warming, repeated draws, rejected B/drawn A, coalesced C/D, draw refusal with exact
retained pixels/stamp, enable/disable epochs and rebinding/full activation. Each mode requests exactly two explicit
Quick readbacks, with zero native target-read requests. Reader/view counts return to zero and teardown succeeds.
Evidence: `native_core/fast_proof/20261130_trace56_native.json` and `20261130_trace56_native_identity.json`
(the metadata confirmation records RTX 4090/driver 2604679168/Qt 6.12.0 for both selected hosts); retained driver:
`.artifacts/scratch/reactivity_resume/trace56_native_proof.py`. This is direct native stamp proof; real production Qt
cycle/swap observation remains unrun under the existing live-run hold.

Cadence values are explicitly **observed samples**. Missing or ambiguous observed joins refuse logical metrics;
even all matching companions leave overall capture coverage unknown and native freshness acceptance unavailable.
Losing an entire raw/logical pair cannot be detected from companion counts alone. Persisted sink/rolling-chain
health below detects retained-byte loss independently. Trace-disabled cost is fixed
storage and atomic policy checks at accepted/drawn edges, with no maps, clocks, queries, idle polls or trace events.
A Qt swap measures a presentation boundary; audio input-to-visible latency still needs input-side timestamps and
physical display evidence where the claim requires it.
Mailbox replacement can restart logical revisions inside one runtime. Conflicting repeated publication keys
therefore refuse observed repeat counts as well as freshness joins; binary events cannot reconstruct the absent
engine/activation identity. The general trace decoder names 86/87 without treating them as Python draw events.

The existing trace sink now publishes `<trace>.health.json` only from its first close after a normal writer drain,
flush and close, zero pending/dropped/error records, and a quiescent producer fence. A timed-out first close can
never certify the run later. Unsupported interpreters or GIL-disabled CPython refuse clean certification. Trace
producers remain nonblocking; explicit tracing adds an active-attempt token and set operations per attempted record.
The join uses the supplied close budget; filesystem receipt publication is synchronous and is not a hard wall-time
guarantee. No work is added when tracing is disabled.

The binary record layout stays v1. Each segment begins with writer-only metadata event 88 carrying a run nonce and
segment ordinal, so byte-identical data from another run cannot reuse an old receipt. Old receipts are invalidated
before startup truncation or rotation. Incremental writer hashes avoid rereading retained files during close.
Both trace report CLIs validate ordered names, headers, nonce/ordinal, exact bytes/SHA/counts and complete record
tails against the same buffers they analyze. Metadata is removed before timing/cadence metrics. Missing receipts
leave sink health `unknown`; a present inconsistent receipt is refused loudly. Retention pruning reports `pruned`,
never whole-run clean health. Receipt integrity establishes sink/retained-chain health only; source event emission,
resolved logical joins, production Qt swaps and physical response remain separate gates. Native freshness acceptance
therefore stays unavailable even with `trace_sink_health=clean`.

The audited CPU/binary gate passes 82 checks, including whole-pair loss, missing/extra/mutated/truncated segments, nonce
mismatch, startup interruption, pruning, writer failure after dequeue, stalled producers, timeout then late completion,
atomic sidecar failure and reserved-marker refusal. Run it with:
`python -m pytest -q tests/test_frame_trace_health.py tests/test_frame_trace.py tests/test_frame_trace_cadence_identity.py tests/test_frame_trace_cadence_native.py tests/test_frame_trace_cadence_long_gaps.py tests/test_frame_trace_gc.py tests/test_first_use_frame_trace_contract.py`.

---

## 13. Response views are diagnostic, not another mandatory marathon

The existing response tools remain valuable because they explain *why* L changed:

- generic music envelope/report from `waveform_music_response.py`;
- mode adapters such as Waveform, Extruded Bubble, Neon Lake and Bubble response comparison;
- new Tier 2 modes need a lightweight response adapter only where a meaningful visible measure exists.

Capture an accepted reference response view with the baseline. Its source is the same native record that reaches the L
digest seam, under the same frozen fixture and original input order. Store only explicitly whitelisted, pooled response
measures in fixed input-index buckets (counts, minima, maxima and means); never store raw records, waveform samples,
positions, trajectories or audio. Waveform's response adapter pools retained valid knot half-width and emission from the
used ring slots, plus the used Pulse Rim appearance field while its native strength is positive. These are
geometry/light input aggregates, not acoustic energy or visible contribution. Burst instance counts remain
fixed-capacity draw structure, never event counts; burst/cohort rows are not pooled. Bind the view to its schema,
recording/manifest, fixture and selected material/window, and publish it in the same transaction as the accepted L
reference.

Extruded Bubble additionally pools positive reacted physical radii from the **used standalone-shell instance
stream**, reporting `shells.radius.mean`, `shells.radius.max` and `shells.positive_instances`. Production
`extruded_bubble_values.state_values` uses `bubble_instances`, whose eight-float rows put physical radius at lane 3;
lane 7 is the nominal lens radius and is not this measure. Only `shells_floats` used entries are inspected, with
stride/capacity/finiteness checks. Nonpositive radii do not contribute. Cluster-union members, coordinates,
opacity, order and unused capacity are excluded. This measures consumed shell size, not musical energy, projected
area, visibility, or the entire bubble population; projection, depth, alpha and occlusion remain separate gates.
The existing activity/count lanes remain structural/context measures. Earlier EB views lacking these radius
groups are insufficient and refuse; this mode-local diagnostic change does not migrate other modes' references.

On ordinary passing compares, do not collect or replay this view. On an L failure, the exact compare can stop at its
first differing input; then one bounded diagnostic replay collects the current view over that same failing
take/window for comparison with the saved accepted view. It does not rerun the old implementation. Keep this
additional diagnostic work distinct in the report and cost accounting. A P-only capture has no response-view work.
Escalate to broader response plots only when needed.

The older tools above are investigative adapters. Several run their own simulations, consult mutable presets or
retain richer data, so their output cannot silently substitute for an accepted view of the actual consumed native
record. A mode without a meaningful, verified response measure reports that limitation explicitly.

The response view is not allowed to replace exact L/P identity, and it does not choose new acceptance windows on every
run.

---

## 14. Proof economy and hard budgets

The workflow is deliberately asymmetric: cheap while iterating, complete once when the affected mode is ready. Which
change triggers which run is 1.1; this section keeps the budgets and what each run contains.

### 14.1 Ordinary development loop

- **Logic/reactivity edit:** one relevant L take/window first. Target: roughly 30–60 s wall time.
- **Known challenge regression:** that fixed challenge's L/P/T layer(s) first.
- **Shader/resource/render edit:** the smallest relevant P challenge/branch sentinel first; canonical P is deferred to
  end-of-pass unless the change is broad enough that the full render oracle is immediately useful.
- **Timing/freshness edit:** targeted T proof; do not waste P to answer a cadence question.

On the first failure, stop and report the first differing input/frame. Do not continue the rest of a doomed set.

### 14.2 End of one mode optimisation/port pass

Run that mode's complete admitted set once:

- all required L canonical/window material;
- one canonical P take;
- its challenge P windows and branch sentinels;
- T/C only where the work can affect them or where the owning port checklist requires them.

**Target: a normal per-mode end-of-pass set should fit within about 5–10 minutes, and should not exceed ~15 minutes
without redesigning the harness or proving why the extra work is indispensable.**

The existing >10 minute `--full` acknowledgement remains useful, but it is not a license for a 45–120 minute routine
run. Add a second hard guard for very large plans: an agent must not start an estimated >15 minute per-mode proof or
>30 minute multi-mode/milestone proof without an explicit lead/operator milestone decision. The tool prints the
components responsible so the waste can be removed instead of normalised.

A completed affected-layer receipt can be composed with later CPU-only exact work when the lead proves the
complete rendering input sequence is unchanged. Bind the accepted implementation and actual P receipt, recording,
fixture/settings/seed/presentation, module, program and resources. Compare every changed calculation at the actual
P owner over its full canonical/challenge prefixes, with exact output equality and unchanged deterministic state
owners. Ordinary-view L identity alone does not establish expanded-view P inputs. State whether equivalence is
proved by complete sequence comparison or by audited stateless-function equivalence and deterministic-owner
composition. Retain counts and hashes in a composite receipt; do not claim a fresh pixel replay or direct comparison
to deleted streams. If any premise is missing or a rendering input changes, run the affected P cases normally.
This reuse never establishes T or C and never replaces the durable reference bytes.

### 14.3 Global/milestone sweeps

All-mode proof is reserved for a change with genuinely broad authority, such as:

- Vulkan/Qt/driver/shader-compiler milestone;
- native ABI/core packet change affecting every mode;
- shared DSP/reactivity owner change with verified broad reach.

A mode-local optimisation never triggers all seven Tier 2 modes "just because the suite exists".

Global sweeps may be longer, but are one milestone operation, not repeated after every agent/build. Once GPU-side P
hashing exists, use it to reduce those milestone costs without reducing frame coverage.

### 14.4 Extruded Bubble tool overhead: measured reduction and stopping point

Extruded Bubble's measured 6.5–8.5 minutes for a 60 s **L-only** replay is harness overhead; production itself advances
its logic at real time. The measured correction below is complete for the current scope. Operator, 30 Nov:
accept the 166.16 -> 114.25 s reduction and stop chasing further EB cuts; prioritize reliable all-mode packaging,
documented tooling, capture-health receipts and savings in other proof paths.

The ABI 54 diagnostic API prepares the immutable runtime schema/program/reflection once in an owned CPU-only
capsule and calls the canonical packer for every changing input. Layer L keeps one resident entry per instance under
the complete size/variant key and caches only invariant source attribution after the first successful pack. It retains
no renderer resources, settings, record, card or packed output. The one-shot API remains the byte/refusal oracle.
GitHub native run 46485133562 built checkpoint `ec4f5b934`; five actual native equivalence/refusal/lifetime tests and
29 consumer/loader checks passed. On that same build, all L digests of the identical 546-input EB sequence match:
one-shot 37.79 s, prepared 17.70 s (53% less harness wall time). Bubble and EB repeat/drop controls also passed.
Evidence: `native_core/fast_proof/20261130_prepared_packer/{oneshot54,after}.json`. Measure the corrected full-canonical
cost before permanent capture; this bounded CPU result establishes neither product timing nor pixel fidelity.
The subsequent ABI 55 full-canonical `human_heavy1` L run completes all 5,455 inputs in 166.16 s, zero route/core
refusals (`20261130_prepared_packer/full_canonical55/cost.json`). The subsequent measured correction and operator
stopping decision below supersede the earlier <=1 min EB target.
The next bounded correction serializes the current generic input's settings/card once for both the native packer and L
digest, without retaining mutable values across inputs. Preserve the generic reference decoder's schema-header
check, then unpack only the record fields used by pass draw predicates through the existing layout owner. The
diagnostic native packer checks byte size; it does not provide the stream reader's full range admission. Generic
reference decoders otherwise unpack fields, so their unused arrays need no second Python allocation.
Require identical blocks, refusals, dynamic predicates and every selected L column before accepting this tool change.
The final header-preserving candidate matches all columns of the same 546 EB inputs (14.17 s; measured alongside
the separate P comparison, so not an isolated full-cost result). Focused predicate/layout/serialization tests include
same-size corrupt schema/declared-length header refusals. Evidence:
`20261130_prepared_packer/serialized_predicates_checked55.json`. The isolated full-canonical run completes all 5,455
inputs in 114.25 s (`full_serialized55/cost.json`), down from 166.16 s. All L columns match the prior full run.
This is the accepted current EB proof cost, superseding the <=1 min target for this mode; retain the profile for a
future concrete need rather than holding all-mode packaging for another EB optimisation round.

For owner pixel parity, `owner_render_parity.rendered_parity` applies diagnostic warm-all after each generic
program installation on both routes and their controls. Require native draws on each route alongside the existing
logical, region and exact pixel checks. Spectrum, unprimed and ordinary native-only runs retain product preparation.
Use ordinary runs to measure first-draw timing. A paired replay is deliberately independent of warm-up duration.

Pixel replay also needs deterministic diagnostic preparation. ABI 55 adds a default-off, per-mode warm-all policy:
queued pipelines finish in the input's existing record, which can then draw, without another material frame or target
readback. The idle path does not read the flag. Ordinary warming retains its budget and cadence. The explicit
warm-all stale-queue edge rebuilds once, then refuses another stale result. GitHub run 46487816660 built ABI 55 from
`fe845f102`; the bounded native draw/readback and player proof is recorded in 17 D. Full canonical acceptance remains
a separate gate.

---

## 15. Who may choose what

This is deliberately strict because proof that changes its own oracle is not proof.

### An implementation/proofing agent MAY

- choose arbitrary local recordings/windows while reproducing a defect;
- run a smaller scoped accepted subset during development;
- propose a new challenge recording/window with evidence;
- propose moving a mode's fixed canonical P take;
- propose a new branch sentinel when it discovers a materially distinct path.

### An agent MAY NOT during acceptance

- choose whichever recording currently passes;
- replace Nightsolong as Tier 2 canonical material without a recorded decision;
- move a fixed challenge window;
- drop a challenge/sentinel because the full set is inconvenient;
- re-record an admitted take in place;
- re-baseline a mismatch automatically;
- broaden a pixel tolerance to make a new run green;
- classify its newly added mode as Tier 2 by itself.

Promotion, replacement and demotion of material are explicit lead/operator decisions with reasons committed beside
the proof definition. Re-baselining is the operator's alone (9.2).

---

## 16. Proposed runtime budgets after this redesign

These are **budgets/targets**, not claims that current tools already achieve them. The first implemented run records the
actual timings and future estimates use measured values.

| Work | Normal target | Notes |
| --- | ---: | --- |
| Scoped L on one relevant 60 s take | <= ~1 min target; EB accepted at 114.25 s | Challenge windows can be cheaper even with logic pre-roll; EB stopping decision in 14.4. |
| Scoped L challenge/window | seconds to ~1 min | Warm logic from input 0, compare only window. |
| Short P challenge/branch sentinel | ~1–2 min target | 4K render can pre-roll; readback only the fixed window. |
| Full canonical 60 s P with current CPU readback | ~3–5 min expected | End-of-pass, not inner loop. |
| One Tier 2 end-of-pass set | ~5–8 min target | Nightsolong canonical + warm L windows + only applicable short P challenges/sentinels. |
| Bubble Tier 1 end-of-pass | ~8–12 min target | Three full L takes, warm windows, one full P, short challenges/sentinels. |
| Extruded Bubble Tier 1 | same order after L harness fix | Current 45–55 min path is rejected as tooling debt. |
| All modes | milestone only | Never routine after a mode-local change. |

If measured reality misses these budgets badly, optimize/split the proof mechanism before accepting the inflated runtime
as permanent process.

---

## 17. Implementation checklist

The tools do not yet implement this complete method. Implement in this order so protection and cost guards land before
new expensive captures.

### A. Protect and identify the corpus first

- [x] Add committed `tools/baselines/reactivity/recordings.json` (or equivalent) with recording SHA/size/schema,
  semantic roles and fixed input-index windows; **no PCM/audio**.
  Done 30 Nov: nine recordings (SHA-256, bytes, schema 2, inputs, duration, roles, admission reason, windows as input
  indices; ~11 KB, no path, no audio); owner `tools/recording_corpus.py`.
- [x] Establish the operator's protected master corpus outside every checkout; copy/verify every currently admitted
  recording into it before any further baseline work.
  Done 30 Nov: `recording_corpus.py init-master` copied all nine (never linked: link count 1), both copies verified
  against the manifest; the path lives only in the git-ignored `tools/baselines/reactivity/corpus.local.json`.
- [x] Treat `logs/visualizer_recordings/` as a replaceable working corpus. Add a verify/restore path from the protected
  master; never restore automatically from an unverified file. Done 30 Nov: `recording_corpus.py verify [--master]`,
  `restore NAME|--missing` (only a missing file, only from a master copy that verifies; a same-named file with another
  hash is refused, never replaced). Working copies are not marked read-only: the attribute is shared by every hard link
  and `agent_handover.remove_tree` clears it to delete a link.
- [x] Recorder refuses to overwrite an admitted name. New recordings are staged, hashed, then explicitly admitted.
  Done 30 Nov: `record.clip_name` refuses every admitted name, even with its file missing (the GUI shows why); a take
  under a new name is staged in the working folder and admitted by `recording_corpus.py admit NAME --roles --reason`.
- [x] `worktree_prepare.py` keeps the no-folder-junction rule, never touches the protected master, and verifies admitted
  working hashes before exposing them to acceptance proof. Tests prove worktree retirement cannot alter the master.
  Done 30 Nov: an admitted recording is linked only when its SHA-256 matches (missing or changed: reported as a hard
  stop, not linked); a working folder overlapping the master is refused; `tests/test_recording_corpus.py` retires a
  prepared worktree by `agent_handover` and by `git worktree remove` and the master's hashes and link counts hold.
- [x] Add a negative test showing that a write through a worktree hardlink would affect the working file, so future
  maintainers do not mistake hardlinks for immutable protection.
  Done 30 Nov: `test_a_write_through_a_worktree_hard_link_changes_the_working_file_but_never_the_master`.

### B. Encode tiers/material deterministically

- [x] `reactivity_store`: add `TIERS`, fixed canonical material, challenge windows and branch sentinels in place of the
  old `ACCEPTED` shape.
  Done 30 Nov: `TIERS`, `CANONICAL`, `FIXTURES` (Oscilloscope: Cobalt Terminal), `SENTINELS`, `material(mode)` (windows
  from the manifest), `material_problems`; `native_record_identity --stored` selects structured manifest material,
  with keys retaining recording, window, role and run. The Tier 1 regime and Tier 2 warm
  windows are declared in the manifest but not yet selected (section 6, with 17 C): `material_problems` names them.
- [x] New modes default Tier 1; demotion requires an explicit recorded decision.
  Done 30 Nov: `tier()` of an unlisted mode is 1; `tier_problems` fails a Tier 2 entry without `TIER_DECISIONS`.
- [x] Keep `nightsolong_acousticsoft1` as Tier 2 canonical take by default.
  Done 30 Nov: `CANONICAL[2]` (L and P); another take only through `CANONICAL_OVERRIDES` with a recorded decision.
- [x] Admit `samesea_sustainedchallenge`; determine and commit the exact failure window from the current smoothing
  evidence. Map it only to the modes/layers it genuinely exercises. Done 30 Nov: inputs 3366-4085 (37.0-45.0 s, 720
  inputs). From the replay traces that exposed the gap (Bubble's old hero smoother against its unsmoothed twin, same
  recording SHA): the 8 s window with the largest smoothed-to-raw gap of the big bubbles (.115; seconds 41-44 at
  .12-.15), lead-in included; on the same trace Extruded Bubble's busiest big-bubble window (1 of 52). Bubble and
  Extruded Bubble, L only (simulation state, not presentation or delivery).
- [x] Convert old Extruded Bubble alternate-offer coverage into short branch sentinels rather than deleting it.
  Variant b and three distinct Choice offers use L and P on `human_heavy1` inputs 2619-2978 (4 s, warm). The frozen
  fixture already resolves the old light-type-0 offer, so the explicitly admitted Deep Light edge replaces that
  duplicate. Expanded-owner and native controls for this corrected edge remain open; no references are restamped.
- [x] Where possible, verify that every materially distinct native program/variant identity has a declared sentinel or
  is covered by the canonical fixture.
  The operator's 1 Dec High-only scope removes the earlier Balanced/Performance P sentinel declarations.
  Extruded Bubble's admitted scene-sample variant is High's 4 samples. The 1 Dec 3D tier proof-boundary correction
  below supersedes tier-name-only reachability
  check: a stripped logical key never proved what the owner consumed. The typed presentation fact now reaches
  the actual owner and program-sample controls; native draws and material admission remain separate gates.
  A multi-program mode without an enumerator fails closed.

### C. Fast warm windows

- [x] `native_record_identity`: support fixed start-input/length windows while running logic from input 0. Acceptance
  uses original recording frames, without the port script's pauses/orbits/switches; first differences report absolute
  input indices. P delivery generation retains the complete prefix for the player.
- [x] Selection is manifest-driven. Generic RMS/bass/flux analysis may propose windows but cannot alter acceptance
  windows at compare time.
- [x] Add `--settings-file` / equivalent acceptance-fixture loading; presets are never read as baseline oracles.
  Activation selects Custom so a mutable preset cannot overlay the frozen fixture. Store preflight binds recording
  SHA, manifest digest, fixture/resolved settings and verified actual module SHA/ABI. Undefined windows and stale
  provenance refuse before replay. Capture requires a reason, forbids controls and stages L until all selected runs
  succeed. Canonical Oscilloscope temporary-store capture/compare matched 5,455 original inputs; changed recording
  provenance refused. This is tooling evidence, not a permanent baseline admission.
  A selected L window must contain a drawn input; drawn pre-roll cannot make an all-undrawn window judgeable.
  Profile-driven pre-roll cut: stateless block packing is skipped only outside judged L with no P deliveries or
  controls. EB same-150-input A/B: 11.020 -> 4.735 s; every selected digest, including geometry, matches. Full canonical
  packing remains a separate cost problem (E); no product cadence or simulation work was removed.

### D. P without needless full readback

- [x] `native_stream_player`: allocate a 4K P target (`--scale 4k`, store default; 3840 x 2112).
- [x] Generate Oscilloscope deliveries at the expanded presentation before claiming product 4K geometry. A large target
  alone does not rescale layout-dependent settings/record values: the short Oscilloscope image occupies roughly 445 x
  250 pixels within its 3840 x 2112 target. `native_stream_cost` shares this rescale limitation. Existing target-scale
  equivalence/control evidence remains diagnostic, not proof of expanded product geometry. Oscilloscope points are
  normalized. The first tool candidate projected its field/layout settings and card through production expansion
  helpers; it is superseded by the actual expanded production-owner capture in 18.4. The projection implementation is
  removed, and old projected provenance refuses rather than becoming a fallback. The explicit P presentation definition
  lives in `reactivity_store.P_PRESENTATIONS`: Oscilloscope uses a 3840 x 2160 display at DPR 1, default style. Its
  delivery header records the normalized method/dimensions/style; the player uses `--scale card` and refuses double
  scaling, as does the stream-cost consumer. Native 46-input proof now draws a 3812 x 2132 item from that display
  definition; the graticule/beam span the expanded scene, rather than its former 445 x 250 corner. The lead inspected
  input 45's native image. Canonical L digests are unchanged. Other modes without a verified presentation policy refuse
  acceptance P before native work; their target-allocation playback remains diagnostic.
- [x] Make diagnostic startup preparation deterministic without changing material simulation or product cadence.
  ABI 53's elapsed-time pipeline warm-up can withhold 1-2 initial material draws, with persistent pixel differences.
  In the 46-input Oscilloscope diagnostic, one initial native target-read request finishes all 7 units and draws
  input 0; two such children match. Resolve the preparation policy before permanent P, then verify warm-window
  equivalence and a first-difference control under it. ABI 55's scoped candidate is described in 14.4. The player
  enables it for every fresh scene and requires exactly one actual native draw per submitted input, including
  pre-roll. Stored render provenance carries `diagnostic_warm_all_v1` and the presentation descriptor; older policies
  refuse before replay. Native ABI 55: two expanded 46-input children hash identically; the 12 hashes of inputs 34-45
  exactly match continuous replay. Every material input produces one actual draw and one host frame, the warm queue
  is empty after preparation, and target-read requests/pending readbacks remain zero. The setter changes only its
  policy field; it starts off, and the ordinary-warming control still withholds its first draw. Evidence:
  `native_core/fast_proof/20261130_warm55/{summary.json,expanded_verified_a,expanded_verified_b,ordinary,window}`.
  Temporary window-store capture/compare also passes; the alpha-drop control stops at absolute input 34 and retains
  that one PNG. The ordinary negative control deliberately bypasses the new draw guard; its instrumented counters,
  rather than the unmodified player's row/policy labels, establish the withheld first draw.
  Waveform subsequently proved exact native draw counts without extra texture-wait material frames (§18.7);
  the draw-count guard rejects an extra draw rather than hiding it. Legitimate priming stays undrawn.
- [x] Support P readback windows: `--readback-start-input N --readback-end-input END` renders every input from 0,
  reads/hashes only [N, END), and refuses an incomplete prefix. Native Vulkan control: the 12 hashes of inputs
  100-111 exactly match a 112-frame continuous 4K run; a fake cold-state control differs.
- [x] Capture the first differing frame only when a byte-identity compare fails. A moved Bubble record fails at
  its first judged input (100) and keeps only that PNG. Vulkan capture draws twice and refuses nondeterminism before
  storing; scale/window mismatch refuses before drawing. Evidence: `native_core/fast_proof/20261130_warm_player_*`
  and `20261130_player_window_equivalence` in the local evidence root.
  Both draws must return the complete input sequence and every drawn hash; failed child exits and truncated,
  duplicated or misordered indices cannot capture/compare successfully. A first-difference stop must return its
  exact prefix. Window-against-full comparison validates the complete requested range.
- [x] Expose selected-device GPU/driver identity through the canonical native Vulkan device-facts API. The native
  zero-material-frame probe records the selected GPU, driver/vendor/device/API values, pipeline-cache UUID, Qt
  runtime and module ABI, with verified teardown. The ABI 53 build passed the actual RTX 4090 probe.
- [x] Validate the integrated acceptance P path: preflight this runtime before material replay, require stored
  identity compatibility, and stage selected L/P files until the entire capture passes. Complete a temporary canonical
  capture/compare before permanent references are admitted; the existing direct player controls remain diagnostics.
  Successful publication must report the final reference paths, rather than the transaction's deleted staging paths.
  ABI 55 run 46487816660 (`fe845f102`) passes the temporary canonical Oscilloscope capture: all 5,455 L inputs and
  both P draws, 591.4 s total. A separate compare matches every L column and all 5,455 P images, 311.6 s total.
  Final temporary files are `integrated_store55/oscilloscope_L.json.xz` (91,940 bytes) and
  `oscilloscope_P_vulkan.json.xz` (46,492 bytes) beneath `.artifacts/scratch/reactivity_resume/`.
  Evidence: `native_core/fast_proof/20261130_integrated_lp55_{capture,compare}`. The original capture report retains
  its staging-path bug as raw evidence; the final store exists and the independent compare reads those final files.
  The corrected publisher reports final paths after publication (focused positive/competing-writer/failure controls).
  This validates tooling for the verified Oscilloscope presentation, not other modes or permanent baseline admission.
  The earlier full temporary Oscilloscope capture correctly refused 5,454/5,455 repeat differences, with no selected L/P
  publication. Vulkan repeats now stop at the first absolute-input difference and retain failed-capture hashes,
  progress and the differing image pointer; rejected captures are never reported as stored or as a Vulkan floor.
- [x] Integrate all registry adapters and actual ordered resource bytes/changes (meshes/textures/removals), including
  undrawn program epochs, pre-roll and scene recreation. Format 3 and the shared player/cost adapters are described in
  18.2. Root focused gate: 81 passed; source audit found no remaining transport blocker. Native Spectrum's selected
  32-input Vulkan replay passes the exact-draw guard. This completes transport/mapping, not native readiness or P
  admission.
- [x] Prove same-record diagnostic native resource readiness for the changed adapters. Selected ES replay on ABI 56
  refuses at input 0 with zero native draws: failure-only state reports two pending texture jobs, zero resident textures
  and finished diagnostic pipeline warm-up. Evidence
  `native_core/fast_proof/20261130_resources56/{es_player,es_readiness}`. ABI 57's explicitly versioned/default-off
  preparation policy resolves it through the canonical native resource path; no extra material frame or rewritten
  delivery bytes/flags. The selected ES, Sphere, Neon Lake and Waveform Vulkan checks pass; section 18.3 owns the
  build/receipts and their limits. This is diagnostic preparation, not production timing.
- [ ] Later: implement diagnostic GPU-side tile hashing/reduction with one-pixel/small-region/full-region negative
  controls. Do not weaken current full-frame coverage until this proves equivalent detection.

### E. Cost guards

- [x] Every admitted invocation prints components and measured/estimated wall time before replay; measured material
  keys and per-material layers are retained: selected ordinary L, independent expanded delivery CPU and repeated
  native P capture. P-only work has no L replay; old `l_wall_s` does not estimate the new delivery path. Unknown
  compatible component costs remain unknown and require the explicit budget acknowledgement.
- [x] Keep the existing >10 min `--full` acknowledgement.
- [x] Add a stronger per-mode guard: >15 min requires `--milestone-reason` as well as `--full`.
- [ ] Enforce the >30 min aggregate milestone limit if a multi-mode command is introduced (current CLI is one mode).
- [x] Stop the set at first failing accepted run; never replace part of a selected L capture after later failure.
- [x] Reduce and measure Extruded Bubble L harness overhead. The operator accepts 114.25 s for the complete
  5,455-input run; further EB cost cuts do not block all-mode packaging (14.4).

### F. Response/failure diagnostics

- [x] Capture lightweight accepted response views where useful, containing no raw audio/records. Section 18.5 owns
  the implemented whitelist, count-only limitations and focused proof; no new permanent baseline is thereby admitted.
- [x] Passing compare: do not run the response view.
- [x] Failing compare: compare the saved accepted view against one current replay of the failing take/window only.
- [ ] If a visual smoothing failure is actually freshness/pacing, route it to T and add the right live negative
  control rather than retuning smoothing or expanding P.

### G. Documentation/tests before first new baseline

**3D tier proof boundary:** the legacy `spotify_visualizer.scene3d_detail` key is stripped by production activation
resolution. Injecting it into acceptance fixture values therefore does not select the actual owner's tier:
`OwnerRig` previously resolved presentation through `scene3d=None` and the last validated desktop GPU instead.
Tier sentinels named Balanced/Performance could consequently enumerate those samples while the actual owner
used High. Historical tier-sentinel coverage is unaccepted. Acceptance must carry one typed, concrete presentation
tier resolved through the canonical `scene3d` section owner, independently of logical activation settings, and
supply that same fact to initial bind, subsequent activation and variant enumeration. No stripped key is restored
and no desktop/GPU default may decide acceptance. Explicit canonical High preserves the previously observed
RTX 4090 canonical path; selected-tier proof still requires actual owner program-sample controls.
The later High-only operator instruction removes lower-tier acceptance work. The completed CPU controls establish
the typed transport for product tiers; all permanent references and coverage claims are scoped to High.
The typed provenance hashes `{visualizer, presentation}` rather than the old flat mapping containing the stripped
key. Existing temporary canonical Oscilloscope stores therefore refuse new compare preflight after this migration;
no legacy hash acceptance is retained. Keep their observed native pixels, draw counts and on-branch proof as
historical evidence. No full canonical rerun is required to restore temporary compatibility, and permanent
replacement references had not yet been captured at that boundary; §18.5 owns the subsequent permanent Oscilloscope set.

- [x] Update `Native_Parity_And_Timing_Proof.md`, `Harness_Index.md`, `Docs/Guardrails.md` and tool help so they agree
  on local-only master/working recordings, tiers, challenges, branch sentinels and run budgets.
- [x] Remove/retire old OpenGL routine baseline instructions where Vulkan is the sole judge.
- [x] Tests cover missing/mutated recording, manifest mismatch, moved challenge window, uncovered branch, accidental
  re-baseline, too-costly run, worktree retirement, and protected-master immutability.
  The focused corpus/store gate passes 16 controls in 3.50 s on 30 Nov; expanded acceptance adds valid-but-moved
  window bounds plus changed manifest/recording/fixture/settings refusal before budget/probe/replay (27 checks,
  1.66 s). Accepted bytes stay unchanged. Subsequent production branch admission is recorded below.
- [x] Close protected-mode production-program coverage using actual resolved snapshots and observed draws,
  rather than enumerating an impossible Cartesian product of settings. All eight protected High modes now have
  admitted material, native program/resource controls and fixed windows (§18.5.1–18.12). Initial replacement
  capture and comparison remain separate; Current_Plan.md owns the outstanding sets. Sphere is an explicitly
  unprotected placeholder. The following records the reachability and draw obligations that remain binding.
  Oscilloscope's settings reachability runs the resolved activation through the real
  presentation applier and frame-parameter capture before the production Glow predicate. A dropped setting refuses.
  Reuse each mode's production variant/builder;
  verify the canonical fixture's observed tuple before assigning a sentinel. The mode-local controls must cover:
  - Oscilloscope: the Glow program stage on/off selected at the settings edge. Its successful canonical P tooling
    pass does not establish the other program branch on its own.
    Resolve the frozen fixture plus declared setting edge through the same acceptance-settings/activation owner
    as capture; do not infer Slider branches from Choice offers or 3D tiers. The admitted off control is
    `nightsolong_acousticsoft1` [90,270), L/P, with original input-zero warm prefix. Retained canonical ordinary L
    records all 180 inputs drawn with 6128 beam segments and nonzero bloom; canonical expanded P already reports
    variant `true` and 5455 draws (18.4). The proposed interval is about 1.98 s after about 0.99 s pre-roll. It is a
    branch control, not a selected response regime. The 1 Dec bounded native control at
    `.artifacts/evidence/native_core/fast_proof/20261201_osc_glow_off_control/receipt.json` establishes variant `false`,
    6128 beam segments on each of 180 selected records, 270 original-prefix Vulkan draws, all 180 selected hashes
    and successful teardown. Delivery took 4.86 s and native playback 12.35 s. The child reports zero errors and
    one registry layer-manifest lookup warning; validation layers were not enabled. The lead admits this fixed
    L/P branch sentinel from that evidence. It is not a permanent reference set, repeat-P determinism or live T
    acceptance; those gates remain distinct. The existing canonical on proof was reused without another replay.
  - ES: sample policy, bar pass family (opaque/translucent/no bars), reflection and ghost dependencies. A no-bar tuple
    or skipped pass cannot establish pixel coverage of a drawn branch. At concrete High, the reachable program tuples
    are `{4, 8}` samples (Smooth Edges off/on) × `{opaque, translucent, no base bars}` × floor reflection off/on × ghost
    off/on: 24 finite tuples. Twenty-two can draw material; the two no-base-bars/effects-off tuples are transparent
    negative controls, never successful P coverage. No-base-bars with an enabled reflection or ghost is a real
    effect-only program. Resolve named spec-owned setting edges through the actual activation/model/presentation applier
    and ES parameter/style capture before calling its production predicate. Alpha edges preserve the fixture's RGB. Keep
    all 24 reachable tuples explicit, partitioned by the production `pass_names`: 22 material-required tuples need
    observed native coverage; the two skipped tuples need CPU record controls with positive source bar count, valid
    geometry and positive fade but zero `drawn`/instances. They never need positive P baselines. Enabling either effect
    returns a case to the material-required set. A smaller structural basis or CPU builder checks do not admit missing
    positive tuples. The vertex shader admits a ghost only when the consumed peak exceeds its bar by more than one
    logical field unit (`extruded_height(uploaded, height_scale) * bars_u_field[3]`); base bars and reflections require
    bar height of at least 0.5 in those same units. These tests precede DPR, fit and camera projection, so they are not
    physical-pixel or visible-area measurements. Mirror Faces' actual wallpaper/history is a separate state/resource
    gate. Reuse the actual expanded DPR 1.5 and final fullscreen-fit receipts in §18.4 and the Expanded Visualizer plan
    §0.6. Section18.6 owns subsequent sentinel/P-policy admission and the complete reference set.
  - Sphere is intentionally unprotected and deferred (operator, 1 Dec); no current branch/window/capture work.
    If reactivity protection is later admitted, review sample policy, shadow/soft-shadow eligibility, incoming/outtake
    cohorts and Vulkan winding. A selected outtake program alone would not establish a departing cohort draw.
  - Neon Lake: detail-dependent post effects, style-dependent marks, sun-dependent rays, water lines/reflection,
    reflected-stage dependencies and terrain delta presence. A present all-zero terrain delta is distinct from None.
    At explicit High the sample request is fixed at 4. The finite tuple has Glow off/on, Sky off/on, three reachable
    celestial states (body off, body on without rays, body on with rays), marks off/on, Water Lines off/on, water
    reflection off/on and terrain delta absent/present: 192 material-capable tuples. Rays without a body are
    unreachable. The frozen fixture preserves the resolved code-variant reactivity controls and extends its authored
    terrain once, offline, with production `grow_heightfield`: original cells remain exact, with a persisted smaller
    basin/origin. Replay performs no growth. The 192 named edges combine the 96 nonterrain representatives with
    strictly typed `TerrainOrigin("stored"|"whole")`: retain that authored origin or interpret the same grid as whole
    authored terrain, preserving size, heights and basin. Only the existing Neon terrain Custom key is supported;
    strict normalization precedes its real admission hook and changed results refuse. No arbitrary Custom record,
    fabricated texture, injected delta, new setting or authoring lifecycle is added. A present all-zero delta still
    selects grown. Existing response-lane rankings remain music-window candidates by source independence from
    terrain; old fixture provenance and native pixels do not transfer to the new fixture or origin interpretation.
    Settings reachability and CPU builder checks admit no native material. Actual records must establish positive
    `drawn`; mirrored stages additionally need reflection on, a reflected lines/marks stage and eye height above
    0.001; rays additionally need `shaft_on`, body depth at least 0.05 and nonzero shaft energy. Alpha/strength,
    surface/mark visibility, real terrain resources and relevant consumed events remain distinct draw obligations.
    No sentinel, window or expanded-P admission is added by this enumeration slice; choose native controls sparsely.
  - Waveform: the program tuple carries backdrop identity; dynamic fog/stray/burst/floor-give pass gates are separate
    draw coverage. Do not invent quality variants or enumerate arbitrary continuous backdrop colours.
    The reachable backdrop is the production compiler's code-owned `Environment` policy, with no exposed backdrop
    control: exactly one reachable tuple. The fixed scene sample request and all stage passes remain in that program.
    Settings reachability uses the actual logical/presentation appliers, capture control reads and runtime compiler
    before the registered native predicate. Mist/Free Strands/Sparks toggles and Floor Give change stage counts,
    not program identity. Positive fog dispatch, yielding-floor groups, ribbon/stray vertices, active burst payload
    and the size-dependent floor pre-pass remain separate material obligations; declaring their passes proves none
    drew. The route holds priming history and mismatched/absent framed views. Floor textures and valid actual
    history/cohort/birth streams require native evidence beyond the one-tuple enumeration. Section 18.7 records
    the subsequent native stage control, admitted P policy/windows and completed deterministic reference set.
  Synthetic one-predicate CPU controls prove builder dependencies; short fixed native sentinels cover only branches
  not already exercised by admitted canonical material. Supporting a builder does not establish observed coverage.
- [x] Capture each protected mode's replacement set once after its applicable A–G gates are green. All eight
  initial High/Vulkan sets now pass (§18.5.1–18.12); Sphere remains the agreed unprotected placeholder.
  Routine changes select affected cases/layers; another mode's change does not require repeating a completed set.

---

## 18. The resulting operator workflow

1. **Record/admit once.** Real music remains local. Copy it into the protected master, record its SHA/roles/windows in
   Git, and never mutate that admitted identity.
2. **Iterate cheaply.** Run the one L/P/T challenge that the current change can affect. Failure stops immediately.
3. **Finish a mode once.** Run that mode's deterministic complete set, expected in minutes rather than an afternoon.
4. **Global proof only for global changes.** Driver/Qt/native-core milestones justify broad sweeps; mode-local work does
   not.
5. **Never turn a mismatch into a new baseline by reflex.** Investigate first; re-capture only on 9.2's ground.

Acceptance selects and enables its requested mode explicitly before the production host binding resolves mode
substitution. An existing activation map is copied and the selected mode enabled; unrelated entries remain intact.
An absent map stays absent: the actual owner rig already supplies its selected-mode activation. This preserves
unchanged raw provenance instead of adding a redundant field; both paths have actual initial/target binding controls.
A 1 Dec ES response diagnostic exposed the defect: its code-variant fixture disabled ES, so the real binding selected
EB and the mode-bound presentation correctly refused before input zero. The acceptance overlay now selects/enables
ES at that boundary; the actual-owner control verifies initial and target activation and fixture immutability.
Failure evidence remains in `20261201_es_regime_selection/anything_mixed2/wrapper.log`; it admits no response window.

### 18.1 Select the work explicitly

Selected-case output contains the selected material, cost and blocker counts; it does not repeat unrelated
branches. The mode-only command retains the full inventory and blocker details.

The routine entrypoint is the existing planner with one named case. It resolves the recording, fixed bounds,
frozen settings and declared run; quality is High. Planning never starts Qt, reads audio or loads the native core.

```powershell
# Inventory case names and outstanding admission facts for one mode.
python -m tools.visualizer_replay.reactivity_plan --mode oscilloscope

# Plan one short pixel verification; add --execute to compare it.
python -m tools.visualizer_replay.reactivity_plan --mode oscilloscope --case glow_off --layers P
python -m tools.visualizer_replay.reactivity_plan --mode oscilloscope --case glow_off --layers P --execute

# A focused logical comparison (L is the default).
python -m tools.visualizer_replay.reactivity_plan --mode oscilloscope --case osc_flare_excursion --execute
```

`--case` accepts a unique material role, role suffix or window name. Add `--recording` when a role such as
`canonical` names several takes. JSON output includes the exact backend arguments and the cost estimate; unknown
cost is explicit. `--execute` reuses the recorder's strict corpus/reference/module preflight and compare pipeline,
creates a unique canonical evidence destination, and returns its exit code. `--out` selects an explicit evidence
folder. Missing/stale references refuse; this command never captures or replaces readings. Case ambiguity,
capture execution and bulk execution refuse. Full-mode milestone captures/compares use the explicit recorder
interface below. Once material is admitted, routine checks reuse its fixtures and bounds; do not redo window
selection, branch admission or full canonical captures merely to verify one affected case.

Supporting every mode does not authorize running every mode. `native_record_identity` requires one `--mode` and
defaults to CPU-only layer L. There is no implicit all-mode sweep. Agents select the smallest material and layer
that can falsify their change; use Vulkan alone unless the change can affect the fallback API. `--stored` means the
complete admitted material for that one mode and the requested layers, so reserve it for end-of-pass proof.

Preview one mode before choosing a replay. The read-only planner prints JSON to stdout and starts no Qt/native
work, opens no audio recording and writes no reference. Without material selectors it lists that mode's declared
material, unresolved windows/coverage blockers and P admission policy. With explicit selectors it also estimates
the requested capture or compare, using the same material selector and cost owner as execution:

```powershell
python -m tools.visualizer_replay.reactivity_plan --mode sphere
python -m tools.visualizer_replay.reactivity_plan --mode oscilloscope --recording nightsolong_acousticsoft1 --layers L P --action compare --store-dir .artifacts/scratch/reactivity_resume/full_owner57_store
```

The second command only previews its selected work; it does not run it. `--window`, `--role`, `--run` and `--stored`
follow the execution selector rules. Whole-mode coverage blockers remain separate from the selected command.
The measured Neon single-case preview took 17.311 s because it resolved all 192 configurations: cProfile charged
56.831 of 56.836 s inside selection to `uncovered_variants` (profiling overhead included). Fixture reads were
only 0.462 s; repeated production model/terrain normalization and projection dominated. Selected previews and
selected compare execution therefore leave whole-mode coverage explicitly **not evaluated** (`null` counts).
Mode-only inventory and `--stored` planning retain the complete actual-configuration scan. Every capture must
pass complete material and program-variant coverage after declaration validation and before module loading,
budgeting or replay. Selected compares retain their selected reference/provenance gates without scanning unrelated
sentinels. This introduces no settings cache, alternate predicate or terrain-validation shortcut.
The same one-case command after this correction took 0.244 s wall time (exit 0, 3,105 output bytes); selected
material, fixture, estimate and comparison arguments were unchanged apart from the unique output destination.
Evidence: `.artifacts/evidence/native_core/fast_proof/20261201_neon_preview_profile/` contains the original
profile and the measured `after_preview.json` / `after_timing.json`. These are CLI planning costs, not replay costs.
Missing measured costs stay unknown. A window's pre-roll estimate conservatively uses the full admitted recording
duration without reading input timestamps; measured store costs may refine it. This inventory does not validate
corpus contents, store provenance, native runtime identity or replay acceptance; execution still performs those gates.

| Selection | CLI | Meaning |
| --- | --- | --- |
| One mode | `--mode sphere` | Required; use the registry ID (`shockwave_grid` is Neon Lake). |
| Proof layer | `--layers L` or `--layers P` | L hashes state without rendering; P replays deliveries on the selected API. |
| One admitted take | `--recording nightsolong_acousticsoft1` | Select one recording; its admitted identity is verified. |
| One admitted challenge | `--recording TAKE --window NAME --role ROLE` | Select the manifest's fixed input window/material; undefined material is refused. |
| One declared branch | `--run SUFFIX` | Select the mode's declared run, such as `:wallpaper`; do not enumerate every variant by default. |
| Diagnostic input range | `--start-input N --end-input M` | Half-open L range; logic still warms from input zero. Store acceptance uses admitted `--window` instead. |
| Diagnostic P readback range | `--readback-start-input N --readback-end-input M` | Native player warms preceding state, reads/hashes only the requested range. |
| Complete one-mode set | `--stored --layers L P` | Explicit end-of-pass operation, subject to the printed cost and milestone guards. |

After the relevant reference has been admitted, a scoped L compare is:

```powershell
python -m tools.visualizer_replay.native_record_identity --mode oscilloscope --recording nightsolong_acousticsoft1 --store compare --layers L --out .artifacts/evidence/native_core/fast_proof/osc_scoped
```

Acceptance window/role, P layer/API and store options require `--store`; they cannot silently turn into a full
diagnostic replay. Conversely, store runs use admitted durations/placement and complete native blocks, refusing
diagnostic `--seconds`, `--placement`, `--deliveries` or `--no-blocks` overrides. Use an admitted challenge window
to scope acceptance, or the separate diagnostic capture/player commands below for tool development.

A missing/incompatible reference is a refusal, never a reason to capture automatically. For a bounded tooling smoke
before references exist, omit `--store`, use a short `--seconds` duration and a scratch output folder. The shipped
Studio clip is diagnostic only. To inspect actual selected-device identity without a material frame:

```powershell
python -m tools.visualizer_replay.native_stream_player --probe-runtime --apis vulkan --module-dir release/native_module --out .artifacts/evidence/native_core/fast_proof/runtime_probe
```

Use each command's `--help` for complete options. The player reads its mode from the delivery header; it never loops
over the registry. Target allocation via `--scale 4k` is diagnostic and does not establish fullscreen composition.
Acceptance P requires the explicitly verified per-mode presentation policy; unsupported policies refuse before replay.

### 18.2 Resource-complete diagnostic deliveries

Delivery format 3 records the production route's actual ordered mesh, texture and removal calls in a versioned
`resources.bin` sidecar. Mesh declarations include vertex/instance layouts and storage policy; textures include
their bytes, dimensions, format, mip and in-frame policy. Input rows carry the native item identity and program
epoch, including program changes and resource calls on undrawn inputs. L-only runs do not copy resource payloads,
and this transport does not change the L digest definition.

Replay validates the sidecar before native work and verifies each input's payload batch again before applying that
input's calls. It retains span metadata, live resources and the current batch, rather than every historical payload.
Fresh scenes restore only that item's live state; removals cannot resurrect an old texture or mesh. Program changes
detach the old replay item even on an undrawn input; the next drawn input creates a fresh scene. Older resourceful
streams must be regenerated explicitly; settings-derived assets and placeholder textures cannot substitute for delivered
bytes.

The player and stream-cost tool share these adapters:

| Modes | Native adapter | Resource handling |
| --- | --- | --- |
| Devcurve, Bubble, Oscilloscope, Extruded Bubble | Existing mode harness and canonical program/schema | Delivered resources; EB also retains its separate recorded drift arena. |
| Extruded Spectrum, Sphere, Neon Lake (`shockwave_grid`) | Generic scene with the production program variant/schema | Actual wallpaper textures, terrain/mark meshes and their ordered replacements/removals. |
| Waveform Ribbon | Generic scene with the production Waveform program/schema | Actual floor resources; no synthetic floor factory or extra texture-wait material frames. |
| Spectrum | Dedicated `spectrum_check.Scene/Stream` and native Spectrum item | Its own `present_raw`/settings contract; no generic program alias or generic warm setter. |

Generic playback uses `diagnostic_warm_all_v2` (ABI 57); Spectrum identifies its distinct policy as
`spectrum_record_v1`. The generic policy completes queued pipelines and prepares new texture/field generations through
the existing canonical in-frame path in the same material record. It preserves delivered bytes/upload flags and existing
jobs, requests no additional frame or readback, and starts disabled for ordinary product sources. Its resource-policy
checks occur only at new resource generations, never as an idle poll. This explicitly changes diagnostic upload
scheduling; it does not establish product asynchronous-upload or timing parity. Older policy references refuse instead
of being treated as interchangeable. Section 18.3 records the built native readiness/negative-control gate. Every
material input submitted by the player must produce exactly one native draw. Adapter availability alone does not prove
expanded geometry, pixel determinism or a permanent baseline. Spectrum's cost report explicitly marks scene-pass units
unavailable and measures the whole record; the generic modes retain their unit/whole comparison.

A short diagnostic for one changed adapter, before references exist, is:

```powershell
python -m tools.visualizer_replay.native_record_identity --mode sphere --recording human_heavy1 --seconds 5.5 --deliveries .artifacts/scratch/sphere_delivery --out .artifacts/evidence/native_core/fast_proof/sphere_delivery
python -m tools.visualizer_replay.native_stream_player --deliveries .artifacts/scratch/sphere_delivery --apis vulkan --scale card --out .artifacts/evidence/native_core/fast_proof/sphere_player
```

Choose the changed mode explicitly. The diagnostic script needs enough input for its pause and mode switch;
5.5 seconds covers those edges, while a one-second take is rejected before capture. This script is not an admitted
acceptance window. For an existing long delivery stream, use the player's readback range to warm from input zero
and judge only the needed interval. Avoid generating another complete take when the existing delivery and its
provenance already answer the question.

### 18.3 ABI 57 selected native readiness receipt (30 Nov)

GitHub native-module run [46503448171](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/46503448171)
built `828c81b96fc2373d606cf0c1fe6c3fea59d52f8b`, verified all 48 manifest files and deployed ABI 57 against Qt/PySide6
6.12.0 and MSVC 19.44.35230. Pyd SHA-256: `73be5c81bb807867259a7dd53162d460f5bea44e4b46f3d8b6d7a99a539d6e9d`. Log:
`logs/build_runner_native_module_20261130_221140_666499.log`. Root's policy/transport focused gate passes 94 checks.

Only changed adapters were selected, serially; the existing Neon CPU delivery was reused. These are ordinary-card
resource/readiness diagnostics, not a registry sweep or expanded acceptance set:

| Selected check | Result | Evidence under `native_core/fast_proof/20261130_resources57/` |
| --- | --- | --- |
| ES, inputs 0–31, hashes 20–31 | Exactly one native draw per submitted input; all 12 judged hashes match a separate repeat. Resolves the retained ABI 56 zero-draw failure. | `es_player`, `es_repeat` |
| Sphere, inputs 0–31, hashes 20–31 | 32 verified native draws with actual resources. | `sphere_player` |
| Neon Lake, inputs 0–31, hashes 20–31 | 32 verified native draws with actual terrain/mark resources. | `neon_player` |
| Waveform, prefix 0–94, hashes 83–94 | Inputs 0–62 are legitimately undrawn; the next 32 each draw once, including 20 warm draws. Actual floor resources require no extra texture-wait frame. | `waveform_player` |
| Spectrum cost, start 50/warm span 20 | 240 whole-record timing samples pass actual-draw/teardown checks; unavailable generic scene units are explicitly reported. | `spectrum_cost` |

Spectrum's dedicated player had already passed the same 32-input/12-hash selection on ABI 56
(`20261130_resources56/spectrum_player`); the ABI 57 cost check exercises its unchanged dedicated item. The selected
short CPU captures each contain 547 inputs from `human_heavy1` at 5.5 seconds; the player warms only the required
prefix. This proves startup/resource plumbing, not the complete material or every resource-transition branch.

The explicitly selected field control is:

```powershell
python native/core/python/field_check.py --module-dir release/native_module --rounds diagnostic --apis vulkan --label diagnostic57
```

All 11 controls pass: one first-record draw, field preparation in-frame with zero submitted/pending jobs, unchanged
captured texture flags, ordinary policy-off job scheduling, exact output equality with the settled ordinary job, and a
changed-threshold negative control. Host/composite teardown and Vulkan validation also pass. Evidence:
`native_core/n5_2g/20261130_diagnostic57/summary.json`. The round is opt-in; existing default field rounds are
unchanged. Target readback for this static field control occurs only after its first-record verdict and is separate from
the material player's one-draw contract. Native freshness, physical response and complete expanded-mode P admission
remain open.

### 18.4 Actual expanded production-owner diagnostic

Geometry-dependent presentation must start with a separate production owner expanded before seeding and input
zero. Its explicit virtual display descriptor supplies physical pixels, DPR and display style to the runtime
identity, exact scene rectangle, host bounds and recording route. The descriptor refuses dimensions whose integer
logical identity cannot round-trip to the requested physical pixels. It never infers proof dimensions from the
operator's monitor. The delivery header identifies `expanded_production_owner_v1` and normalized metrics.

This CPU-only path retains the original ordered recording prefix, route records/settings/card, resource operations,
program epochs and any EB arena writes. It does not run an ordinary owner or L block packing, JSON packing or
digests. A separate ordinary L run retains its existing meaning. The diagnostic command requires every display fact:

```powershell
python -m tools.visualizer_replay.native_record_identity --mode oscilloscope --recording human_heavy1 --seconds 0.5 --delivery-only --presentation expanded --display-pixels 3840 2160 --dpr 1 --display-style default --deliveries .artifacts/scratch/osc_expanded_delivery --out .artifacts/evidence/native_core/fast_proof/osc_expanded_delivery
python -m tools.visualizer_replay.native_stream_player --deliveries .artifacts/scratch/osc_expanded_delivery --apis vulkan --scale card --readback-start-input 20 --readback-end-input 32 --out .artifacts/evidence/native_core/fast_proof/osc_expanded_player
```

Unlike the older port script, delivery-only preserves original inputs without injected pauses or mode switches, so
the short duration above can exercise its startup. Select one changed mode and an explicitly meaningful range; a
mode with later first draw needs a longer prefix. `--capture-end-input END` truncates capture to exactly [0, END)
when the recording contains that prefix; it never restarts simulation at the readback window. A header is written
before completion and cannot certify a whole capture; require the producer's complete report and the player's
expected input/hash coverage. Acceptance orchestration runs ordinary L only when selected, then starts the separate
expanded owner only for selected P. It validates completion and exact persisted prefix before native work, and a
failed ordinary L stops before that expanded owner. Reports/references record `delivery_wall_s` separately from
native rendering; capture cost includes both native repeats. The verified acceptance allowlist remains mode-specific
(currently Oscilloscope); diagnostic support for other modes does not admit them. Old projected provenance refuses.

Slice A's selected ABI 57 native controls pass in
`native_core/fast_proof/20261130_expanded_owner57/`: `osc_capture` completes 46 original inputs, `osc_full` and
`osc_repeat` match all 46 native hashes, and `osc_window` matches inputs 34–45 against that continuous replay.
`osc_negative` deliberately drops alpha and changes all 12 judged images (expected exit 1); this diagnostic
`--against` check compares the selected range after replay, rather than claiming stored-compare early stopping.
`es_capture` completes the same 46-input prefix at explicit DPR 1.5; `es_window` and `es_repeat` match all 12 hashes
at inputs 20–31, with exactly 32 material draws each. Both captures report zero route/resource failures.
These short runs prove the actual expanded-owner delivery/native plumbing, not complete mode branches, physical
presentation or permanent admission. The focused root CPU gate passes 64 checks with two older full Bubble/EB
repeat controls deliberately deselected; it includes malformed selectors, real Bubble display-wide world before
seed/input zero, operator-DPR independence, no L work and identical subsequent ordinary L digests.

Slice B's source audit is clear and its focused gate passes 119 checks (two older full Bubble/EB repeats excluded).
The actual native wrapper also passes a scratch-only 0.5 s Oscilloscope P capture/compare with both L constructors
forbidden. All 46 images match, no L result is produced, and the subsequent estimate separates measured delivery
CPU from native render cost. Evidence: `20261130_expanded_owner57/integration_b/summary.json` beneath the same
evidence root. The retained `.artifacts/handover/expanded_owner_integration.py` probe temporarily shortens the
canonical duration for this tooling diagnostic only; its scratch references are not permanent material admission.
Prefix/completion, serial owner ordering, explicit player success, positive stored bytes, stale-report refusal and
unknown old-cost controls are covered by `tests/test_native_expanded_acceptance.py` and adjacent store/player tests.

The full canonical tooling milestone also passes on 30 Nov: one 60 s `nightsolong_acousticsoft1` take, frozen
Oscilloscope fixture, Vulkan only, actual expanded-owner method and ABI 57. Capture judges all 5,455 L inputs, captures
all 5,455 expanded inputs with zero route/resource failures, and repeats native P with exact identity. Capture takes
610.7 s: ordinary L 20.8 s, expanded delivery 18.6 s, native capture/repeat 571.1 s. Its subsequent single compare
matches every L column and all 5,455 P images in 331.3 s: L 21.5 s, expanded delivery 19.8 s, native rendering 289.9 s.
The saved component estimate is 325.5 s, within 2% of measured compare wall time. Passing compare performs no response
replay. The temporary L reference includes 61 response buckets; compressed L/P references total 145,072 bytes. Evidence
reports are `native_core/fast_proof/20261130_full_owner57_capture/reactivity_baselines.json` and
`native_core/fast_proof/20261130_full_owner57_compare/reactivity_baselines.json`; references remain under
`.artifacts/scratch/reactivity_resume/full_owner57_store`. The preview CLI in 18.1 reads these measured costs. This
earlier tooling proof preceded fixed-window and Glow-branch admission. Section 18.5.1 owns the subsequent complete
Oscilloscope reference set. Do not repeat this take for an unrelated change or extend it into an all-mode sweep.

### 18.5 Accepted response views and failure-only replay

An L capture collects fixed input-index buckets from the same native records already being judged, then stores
the view inside that L run. It inherits the run's recording/manifest, fixture/settings and material provenance,
and publishes in the same selected-reference transaction. The view records its own schema/layout/range identity.
Passing compares construct no response collector and do no additional replay. A failed L compare first validates
the saved view, then replays only that selected take/window from input zero through the same ordinary owner. This
response-only path skips L block packing, renderer JSON packing, native digests and logical-frame digests. It
reports its conditional wall time separately. P-only captures never collect a response view.

`response_view.py` keeps only whitelisted scalar or pooled statistics (count/min/max/mean) in fixed buckets. Spectrum
and ES use only active level/peak lanes; ES indices are discarded. Devcurve pools each consumed lane. Oscilloscope
uses flare/drive values without trace coordinates. Sphere and Neon Lake retain their selected drives/counts;
EB adds used standalone-shell physical-radius pools as described in §13.
Bubble additionally pools the active payload radii (the verified native position row's radius component), discarding
coordinates, alpha, order and padding. Positive Bubble/ES instance counts require their corresponding pools.
Waveform pools retained valid knot half-width/emission and strength-gated used Pulse Rim fields as described
in §13, with structural counts kept separate. Its view cannot establish waveform shape, acoustic amplitude or
visible response. No view retains raw audio, native records, point positions
or individual trajectories. An identical view does not prove that unobserved state or pixels are unchanged.

Missing accepted views report diagnostic unavailability without spending a replay; malformed/incompatible views
are explicitly refused. Neither causes automatic re-baselining. Fixed array statistics are required for every
drawn input; optional active-lane statistics must form complete groups with consistent counts. Unknown measures,
bad schema/ranges, incomplete/reordered input, invalid lengths and nonfinite values/results refuse. Reports bound
the changed aggregate list. Packing-only negative controls are explicitly listed as excluded from this record
diagnostic, since their perturbation occurs after the observed record.

A selected standalone diagnostic is:

```powershell
python -m tools.visualizer_replay.native_record_identity --mode oscilloscope --recording human_heavy1 --seconds 0.5 --settings-file tools/baselines/reactivity/settings/oscilloscope_tier2_fixture.json --response-only --start-input 20 --end-input 32 --out .artifacts/evidence/native_core/fast_proof/osc_response
```

It preserves original input order, warms from zero and stops at the selected exclusive end. It is a diagnostic,
not an L/P/T acceptance result. The actual command passes on 30 Nov in 0.9 s, with a loaded 46-input clip and the
selected 20–31 window: `native_core/fast_proof/20261130_response_view/osc_response/native_record_identity.json`.
The focused source/CPU proof covers real ordinary capture versus no-L response replay, accepted transaction
publication, zero passing-compare response work, one scoped failure replay, unchanged accepted bytes, strict
schema/whitelist/privacy checks and aggregate controls. Root's adjacent response/acceptance/store/player gate
passes 165 checks in 11.39 s; two older full Bubble/EB repeat controls are deliberately excluded. The auditor's
bounded source audit is clear after the pooled-group validation fix. No additional native build or GPU sweep is needed.

The standard is unchanged: **accepted behavior must not drift unnoticed**. The process is changed so the standard is
cheap enough to run when it matters instead of becoming a two-hour ritual that people learn to avoid.


#### 18.5.1 First complete admitted mode set: Oscilloscope High/Vulkan

The 1 Dec permanent set closes Oscilloscope's L/P reference work: canonical Nightsolong, its three mode-local
response windows in §6, and the observed Glow-off branch in §17G. Ordinary L remains separate from the independently
expanded P owner (3840×2160, DPR 1, default style). All five L cases and both P cases compare byte-identically.
Both P captures repeat exactly; every native child completes teardown with no route/resource failure.

Evidence: `native_core/fast_proof/20261201_osc_high_capture/acceptance_receipt.json` binds file hashes, counts,
child receipts and the five scoped comparison reports in `20261201_osc_high_compare/`. Capture took 690.5 s;
comparisons totalled 386.5 s. The full canonical comparison took 336.3 s, the three L windows 7.2/23.3/3.5 s,
and the Glow-off L/P check 16.2 s. Committed references contain 7,255 selected L inputs across five cases and
5,635 P hashes across two cases. The capture-only repeat is not paid during ordinary comparisons.

The first scoped-window attempt refused before replay because an acceptance correction inserted a redundant
activation-map key into the frozen Oscilloscope input. Preserving the absent key restored the exact previous
settings SHA; readings were never replaced or restamped. The failed preflight remains in the evidence directory.
The canonical comparison was reused; only the previously unexecuted short cases continued afterward.

Routine verification remains `reactivity_plan --mode oscilloscope --case CASE --layers L|P [--execute]` (§18.1),
choosing only the affected case/layers. Intentional reactivity changes follow §11.1. These L/P results do not close
physical perceived latency, cadence, Qt cycle/swap observation or any other mode's unfinished admission.


### 18.6 Extruded Spectrum High material admission

The lead admits the fixed code-variant-a Custom fixture (`extruded_spectrum_tier2_fixture.json`), expanded
3840×2160/DPR 1.5/default P policy and these L-only response windows on 1 Dec. All bounds were selected once
from the native consumed bar lanes, before any permanent capture; compare never selects them again.

| Recording | Fixed window | Consumed-lane criterion |
| --- | --- | --- |
| anything_mixed2 | es_bar_excursion [1620,2160) | Maximum sum of within-90-input-bucket uploaded mean-bar-level ranges across six buckets. |
| human_heavy1 | es_sustained_bar_level [2160,2700) | Maximum six-bucket mean uploaded mean bar level. |
| ragdoll_quiet_intro_loud_end1 | es_bar_level_rise [1980,2520) | Maximum last-three minus first-three bucket mean uploaded mean bar level; input zero eligible. |

Ties choose the earliest eligible window. All selected inputs are drawn with 29 bar instances. These are coarse bar
excursion/sustained level/relative rise criteria, not onset counts or audio-loudness claims. Exact timestamps,
recording/fixture SHAs and scores are retained in
`20261201_es_regime_selection/selected_mode_enabled/selection_proposal.json`.

Twenty-one missing High material tuples have current bounded native controls in
`20261201_es_branch_controls/coverage_receipt.json`: each independently captures the original human_heavy1 prefix
[0,32), hashes [20,32), checks its actual program tuple and completes Vulkan teardown. Together: 672 draws and
252 selected readbacks; delivery 63.56 s, native playback 51.85 s. Every selected relevant input has 29 eligible
base bars and at least 25 eligible ghosts. The checks prove shader-entry eligibility and observed native draw/readback,
not isolated visible contribution of every pass. Their exact named edges become L/P sentinels on the same fixed
`es_branch` window; the canonical 8-sample opaque/reflection/ghost program reuses its existing native control (§18.4).
The two fully transparent skipped cases remain CPU negative controls and have no P golden.

The static wallpaper/resource replacement and ordinary-restore checks remain distinct. Actual covered-wallpaper
crossfade is still Awaiting Validation under the live-run hold; neither these branch controls nor the new reference
set claims crossfade-history coverage.

The permanent High/Vulkan set is complete. All 25 L cases and 22 P cases compare byte-identically, and all
22 P captures repeat exactly in fresh processes. Capture took 806.4 s; the full comparison took 463.5 s.
The references contain 7,327 selected L inputs and 5,707 P hashes. All 66 native children across capture,
repeat and comparison completed clean teardown without a route/resource failure or early stop. The set includes
the latest fullscreen size (30% wider with proportional height) and preserves the admitted ground position.

`20261201_es_high_capture/acceptance_receipt.json` binds the two reference file hashes and native child reports;
`20261201_es_high_compare/reactivity_baselines.json` owns the comparison results. The frozen LF fixture SHA is
`1e4e12aa89d0a17eb7b201c56c35185f06b658e85e95281abc98d6dff35ee71a`, matching its committed Git blob.
The earlier CRLF response-proposal fixture is JSON-equivalent; its format-only conversion receipt is retained
with the branch controls. No stored readings were restamped.

Routine verification selects one affected case/layer through §18.1; intentional reading replacement follows
§11.1. Reuse this complete set rather than repeating capture or expanding into an all-mode sweep.

### 18.7 Waveform Ribbon High material admission

The lead admits the frozen Custom fixture, expanded 3840×2160/DPR 1.5/default P definition, and three fixed L windows:
`waveform_pulse_excursion` [360,900), `waveform_sustained_width` [4500,5040), and `waveform_emission_rise` [90,630).
Selection used respectively the sum of within-bucket pooled pulse ranges, mean retained knot width, and last-three minus
first-three bucket mean emission. Each uses six fully drawn 90-input buckets and earliest ties; these describe consumed
fields, not audio semantics. See `20261201_waveform_regime_selection/actual_response_lanes/selection_proposal.json`.

**Since 22 Dec 2026 a sixth run, `branch:waveform_key_shadow`**, draws the variant the studio light added (a key light
with its shadow over a mirror floor) on the same inputs as `waveform_stages`; the mode refused a capture without it.

The `waveform_stages` L/P sentinel selects original anything_mixed2 [360,372), warming from input zero. The expanded
owner records positive ribbon, fog, floor-give, prepass, live stray-cohort and active burst payloads;
`20261201_waveform_stage_eligibility/eligibility_receipt.json` records the gates. The bounded Vulkan control
`20261201_waveform_stage_native/child.json` drew 309 inputs after legitimate priming and read back the selected 12. This
is stage eligibility and readback, not isolated visible-pass contribution. The permanent five-case High/Vulkan set is
complete. Capture took 907.1 s and comparison 562.9 s; all five L cases and both P cases compare exactly, and both P
captures repeat exactly in fresh processes. The committed files contain 7,087 L input entries and 5,467 P entries.
Canonical input-zero priming legitimately leaves 63 undrawn entries; the canonical native child draws 5,392 of 5,455
inputs, and the stage-prefix child draws 309 of 372. All six native children across capture/repeats/comparison complete
clean teardown. The selected P windows therefore contain 5,404 actual readbacks plus 63 undrawn priming placeholders.

`20261201_waveform_high_capture/acceptance_receipt.json` binds reference hashes and child reports;
`20261201_waveform_high_compare/reactivity_baselines.json` owns the comparison. Reuse this before-optimisation
set and the scoped §18.1 commands; intentional replacement follows §11.1. Physical cadence remains a separate hold.

The promoted fixture has LF SHA `96de67d43ff77906d80d8cc332efd6d44e348228cfe184917b724d792ce82048`.
`20261201_waveform_stage_native/fixture_format_receipt.json` verifies parsed JSON equality with the historical
response fixture before permanent capture; it does not rewrite any stored reading. All54 closed Oscilloscope/ES
reference entries retain their exact material, fixture and settings provenance.

### 18.8 Spline Curve High material admission

The lead admits Spline Curve (`devcurve`) windows selected once from actual consumed curve extents under the frozen
Custom fixture, before permanent capture. Each consists of six fully drawn 90-input buckets; ties choose the
earliest eligible window and input zero is allowed. The four bass/vocals/mids/transients curve ranges describe
coarse native input extent, not musical onsets, acoustic loudness or visible contribution.

| Recording | Fixed L-only window | Consumed-lane criterion |
| --- | --- | --- |
| anything_mixed2 | devcurve_extent_excursion [180,720) | Maximum sum of within-bucket extent ranges over six buckets and four lanes. |
| human_heavy1 | devcurve_sustained_extent [4680,5220) | Maximum six-bucket mean sum of the four consumed curve extents. |
| ragdoll_quiet_intro_loud_end1 | devcurve_extent_rise [4500,5040) | Maximum last-three minus first-three bucket mean summed extent. |

`20261201_devcurve_regime_selection/{predeclared_criteria,selection_proposal}.json` retains criteria, scores,
recording identities and exact timestamps. The promoted `devcurve_tier2_fixture.json` preserves the captured LF
bytes with SHA `f3c73d02f8e0db15244e91f683442250a6e8a4a63633ab49d5b3658664cb7449`; it is a frozen proof input,
not a mutable preset or a test of authorable defaults. Ordinary canonical Nightsolong L and independently expanded
canonical P remain the Tier 2 full takes. The admitted P definition is 3840×2160, DPR 1.5, default style through
`expanded_production_owner_v1`, with no additional sentinel: this mode has one program and no distinct stage fixture
has been identified.

`20261201_devcurve_expanded_control/eligibility_receipt.json` records the real expanded owner prefix [0,32),
selected [20,32), 96 consumed samples, four positive curve extents and positive foreground-specular alpha. These
are CPU record/geometry facts. The bounded Vulkan control in
`20261201_devcurve_expanded_native/control_receipt.json` confirms32actualdraws,12selectedhashes and clean
teardown in2.209s. Its fresh child uses the preselected GPU/runtime and an explicitly hashed native module.
The lead admits this material. Its initial complete reference set, deterministic P repeat and comparison now pass.
This does not establish physical cadence or isolated visible-pass contribution.

The complete set has four L cases (7,075 input entries) and one P case (5,455 actual readbacks). Capture took
676.7 s and comparison 368.2 s. All three native children drew every input, reported no stop/error and completed
clean teardown. L has no differing inputs and P is byte-identical. The references are `devcurve_L.json.xz`
(143,352 bytes, SHA `de7cf84f00acbe72499784055b9c7f212b6535910380e37b6bcc6847b965d127`) and
`devcurve_P_vulkan.json.xz` (46,456 bytes, SHA `fd775fd693496303af2c63ab143e868a082446eb525405e5f8314c9aeaf8c22d`).
`20261201_devcurve_high_capture/acceptance_receipt.json` binds the files, exact current material/fixture/settings
provenance and child reports; `20261201_devcurve_high_compare/reactivity_baselines.json` owns comparison.
Routine work selects an affected case/layer (§18.1); intentional replacement follows §11.1.

### 18.9 Spectrum High material admission

The admitted frozen codevariant-a Custom fixture and expanded 3840×2160/DPR 1.5/default P definition accompany three
L-only windows: `spectrum_bar_excursion` [1620,2160), `spectrum_sustained_bar_level` [2160,2700), and
`spectrum_bar_level_rise` [1980,2520). Each was selected once from six fully drawn 90-input buckets using respectively
pooled mean-bar excursion, sustained mean, and last-three minus first-three mean; earliest ties, input zero eligible.
These are consumed bar statistics, not audio semantics. The receipt
`20261201_spectrum_regime_selection/selection_proposal.json` records identities and exact timestamps. The LF fixture SHA
is `1b7f78503e92addb69db6e4802f2943646ce06c1c41a7729e109981aa44bcf20`; this is separate from the Spectrum smoothing
investigation.

`20261201_spectrum_expanded_control/eligibility_receipt.json` records a CPU owner prefix [0,32), selected [20,32),
actual expanded geometry and29positive-data bars. The dedicated Spectrum Vulkan control in
`20261201_spectrum_expanded_native/control_receipt.json` confirms32actualdraws,12selectedhashes and clean teardown
in2.074s, with preselected GPU/runtime and a hashed native module. The lead admits the material; the initial complete
reference set, deterministic P repeat and comparison now pass. Physical smoothness/response remains the separate 8.14
hold, not an L/P claim.

The complete set has four L cases (7,075 input entries) and one P case (5,455 actual readbacks). Capture took 690.3 s
and comparison 360.8 s. Both capture children and the comparison child drew all 5,455 inputs, completed without a
stop/error and reported clean teardown. L has no differing inputs and P is byte-identical. The references are
`spectrum_L.json.xz` (128,276 bytes, SHA `199a2bb6c89f2439d39d9fe7b8151bce07571ed4ed0a9e0b9c7df6872463a49e`) and
`spectrum_P_vulkan.json.xz` (43,588 bytes, SHA `9f12ea292975cb59e4621cf81ec00e8ada65d352944cda7a276cad6ce9cf09ae`).
`20261201_spectrum_high_capture/acceptance_receipt.json` binds these files, exact current material/fixture/settings
provenance and native child reports; `20261201_spectrum_high_compare/reactivity_baselines.json` owns comparison. Routine
work selects an affected case/layer (§18.1); intentional replacement follows §11.1.

### 18.10 Bubble High material admission

The existing frozen Bubble fixture and expanded 3840×2160/DPR 1.5/default P definition accompany five L-only 720-input
windows, all selected from eight fully drawn 90-input buckets with positive radius pools, earliest ties and input zero
eligible. Existing `samesea` challenge material remains unchanged. The windows and consumed-radius criteria are recorded
in `20261201_bubble_regime_selection/selection_proposal.json`: ragdoll `bubble_radius_rise` [1890,2610), anything
`bubble_radius_excursion` [1530,2250), cindarellaman `bubble_sustained_large_radius` [3870,4590), dontyousee
`bubble_max_radius_excursion` [4590,5310), and growingpains `bubble_sustained_mean_radius` [4680,5400). These are radius
statistics, not onset counts or audio semantics.

`20261201_bubble_expanded_control/eligibility_receipt.json` records CPU owner prefix [0,32), selected [20,32), positive
radius and alpha, ambient and trail payloads. The dedicated Bubble Vulkan control in
`20261201_bubble_expanded_native/control_receipt.json` confirms32actualdraws,12selectedhashes and clean teardown
in2.056s, with preselected GPU/runtime and a hashed native module. The lead admits this material; the initial complete
reference set, deterministic P repeat and comparison now pass. The control does not isolate visible contribution of
every pass or establish physical cadence.

The initial complete set has nine L cases (20,685 input entries) and one P case (5,455 actual readbacks). Capture took
843.9 s and comparison 565.2 s; all three native children drew every input and completed clean teardown without
a stop/error. Every L input and P readback compares identically. The references are `bubble_L.json.xz`
(364,580 bytes, SHA `2fd0fe11904dd9ef876789fa4515c042c49f81969b11a7633b5f2e6bdc5bce1a`) and
`bubble_P_vulkan.json.xz` (46,460 bytes, SHA `82925515259f604c97f1856cdc6d00ac9b85997fe0adf5aacf6b6d89cc95b080`).
`20261201_bubble_high_capture/acceptance_receipt.json` binds current material/fixture/settings provenance and
child reports; the sibling `key_migration_receipt.json` binds the post-comparison removal of four obsolete pipe-format
keys per layer. The exact admitted entry mappings have identical before/after hashes; raw pre-migration files are
retained as evidence. No reading was changed or recaptured for this migration.
`20261201_bubble_high_compare/reactivity_baselines.json` owns comparison. Routine work selects the affected
case/layer (§18.1); intentional replacement follows §11.1.

**Intentional fullscreen outline revision (2 Dec, `7b7a35a85`).** The existing bounded stroke rule now follows
fullscreen drawn scale; ordinary/adjusted complete settings maps and Border Scaling=0 pixels remain identical.
Root reviewed before/after native pixels. The old canonical comparison stops at its intended first change, input 2.
Only `bubble_P_vulkan.json.xz` is replaced under §11.1: deterministic capture/repeat passes all 5,455 frames in
719.7 s; the published-file comparison passes all 5,455 in 305.3 s, zero differences, clean native teardown.
The current P file is 46,556 bytes, SHA
`fb169e9cee791a18272b2a74452955ef3371f5b98d95c10507d1a04b62de616b`.
Material, fixture, recording, settings, presentation and input provenance are unchanged. The original P file is
preserved, and all other 15 reference files (including all L files) remain byte-identical. Receipt:
`.artifacts/evidence/native_core/fast_proof/20261202_bubble_border/slice_receipt.json`.

**Glow Brightness sentinel (16 Dec, an admission, no rebaseline).** The opt-in Glow Brightness (`db7f8c9de`, 12 Dec,
after that morning's re-capture) gave Bubble a second program that the set did not list, so every Bubble capture was
refused. `glow_brightness` (`:bubble_particle_glow_brightness=4`, L and P) runs on `human_heavy1` inputs [20,32), where
the 1 Dec owner receipt shows the ambient points and light drawn. Its 12 frames repeat exactly and all differ from plain
Bubble's at the same inputs. The nine L readings and the one P reading from before are identical in the new files; the
canonical L take and one L window were compared again on ABI 63 and match. `bubble_L.json.xz` is 364,444 bytes, SHA
`8b85e47c302464e353e883fb69e7f41cedabafb3622c5e1f7bf0683682c30af7`; `bubble_P_vulkan.json.xz` is 47,116 bytes, SHA
`eb63060b5d906908eb30163597d252f6e67972d5cc8170eaea46a1fdaf2872c1`. Receipt:
`.artifacts/evidence/native_core/fast_proof/20261216_bubble_glow_brightness/`.

**Class isolation.** `tests/test_bubble_outline_controls.py` checks Settings and Studio against the same
presentation controls. Each width multiplier affects only its own class, including its ghost, on card and
expanded synthetic inputs. Border Scaling governs their shared viewport growth. The seam check witnesses
width changes across a tile boundary. It cannot establish equivalence with an unculled reference.

### 18.11 Neon Lake High material admission

The lead admits the frozen extended authored fixture
`shockwave_grid_tier2_fixture.json`, LF SHA
`5dbb1b2b31e53547bb9758cba62a801a721afdc7f8a1316ecdf973fb18289279`, and an independently expanded
3840×2160/DPR 1.5/default production owner. Replay performs no terrain growth or authoring mutation.

The three admitted L windows reuse **rankings only** from
`20261201_neon_regime_selection/selected_mode_enabled/selection_proposal.json`, whose earlier fixture SHA was
`86989d36bcb8884d8c98e488e86c11d3cf648e08edfb23181d1b9d345014f08b`:

| Recording | Fixed L-only window | Consumed-lane criterion |
| --- | --- | --- |
| anything_mixed2 | neon_sky_pulse_excursion [1170,1710) | Maximum sum of within-bucket sky beat-pulse ranges across six buckets. |
| human_heavy1 | neon_sustained_terrain_drives [2250,2790) | Maximum six-bucket mean pooled basin reaction-band drive. |
| ragdoll_quiet_intro_loud_end1 | neon_terrain_drive_rise [0,540) | Maximum last-three minus first-three bucket mean pooled reaction-band drive. |

These lanes are independent of static terrain size/origin through production logical capture, `frame_terms` and
`bind_reaction`; unchanged frozen reactivity controls permit ranking reuse. Old fixture/settings provenance, geometry,
resources, native pixels and visibility do **not** transfer. New captures bind the extended fixture. Each window has six
complete all-drawn 90-input buckets; ties choose the earliest and input zero is valid, so the ragdoll window has no
invented warm prefix. The measures describe consumed pulse/drives, not onset counts or audio loudness.

The authoritative finite High set remains all 192 program tuples from §17G. The actual resolved canonical
fixture selects marks **off**, so the explicit 191 named L/P sentinels exclude only its matching tuple and cover
every other tuple on `human_heavy1` [20,32), with original input-zero prefix [0,32). Both existing marks-on
stored/whole all-on controls remain sentinel cases. Their native receipts and the remaining explicitly selected
controls must jointly establish actual resource/record prerequisites, exact native draws/readbacks and clean
teardown. Builder reachability and CPU qualification alone do not admit those controls.

The complete native aggregate passes: `20261201_neon_native_selection/coverage_receipt.json` binds the 190 new
controls and the two reused all-on controls to all 192 unique High tuples. Together they draw 6,144 original
prefix inputs and hash 2,304 selected inputs. The 190 CPU qualifications took 1,097.214 s; the new native selection
took 445.871 s. Every new child checks the preselected Vulkan device/runtime before and after replay, the exact
module file and clean teardown. Reused controls match ABI/Qt/module runtime but carry no retrospective selected-device
fact; permanent acceptance preselects that runtime for every case.

The lead admits these settings, windows and P policy from that evidence. Branch flags and resource checks establish
prerequisites, not isolated visible contribution. The initial complete reference set, deterministic repeats and
comparison now pass. Routine changes select the affected named case, rather than all 195 admitted cases.

The complete set has 195 L cases (9,367 input entries) and 192 P cases (7,747 selected readbacks). Capture took 1,960.8
s and comparison 1,300.4 s. All 576 fresh native children completed their original prefix, drew every input and reported
clean teardown without a stop/error. All L entries and P readbacks compare identically. Publication reports
`retired_material_keys={}`: only current material keys exist, with no stale entries to remove. The references are
`shockwave_grid_L.json.xz` (177,712 bytes, SHA `eb6acff1cc90509f736964ed54adc37ae34886b5ee424769b817a1e1c14bb830`) and
`shockwave_grid_P_vulkan.json.xz` (76,868 bytes, SHA
`02eacb1c554de13659835901378305815ec18bb9e1fecb837c5845dcf5838667`).
`20261201_shockwave_grid_high_capture/acceptance_receipt.json` binds the reference hashes, current material/fixture/
settings provenance and child reports; `20261201_shockwave_grid_high_compare/reactivity_baselines.json` owns comparison.
Intentional replacement follows §11.1; physical cadence and isolated visible-pass contribution remain separate gates.

### 18.12 Extruded Bubble High material admission

The existing frozen Tier 1 fixture, `samesea_sustainedchallenge`, variant b and three distinct Choice sentinels remain
in use. The corrected Deep Light edge replaces the old light-type-0 sentinel because that offer resolves to the
canonical frozen setting. The admitted expanded P owner uses 3840×2160/DPR 1.5/default. The five L windows below were
selected once from actual positive used-shell radius fields; each has eight fully drawn 90-input buckets, positive
shell/pool counts and earliest ties, with input zero eligible. These are shell-radius statistics, not audio or event
semantics.

| Recording | Fixed L-only window | Consumed-radius criterion |
| --- | --- | --- |
| ragdoll_quiet_intro_loud_end1 | eb_shell_radius_rise [1890,2610) | Last-four minus first-four bucket mean shell radius. |
| anything_mixed2 | eb_shell_radius_excursion [270,990) | Sum of within-bucket mean-radius ranges. |
| cindarellaman_heavy2 | eb_shell_sustained_large_radius [90,810) | Eight-bucket mean pooled maximum radius. |
| dontyouseemetrying_mixed | eb_shell_max_radius_excursion [3060,3780) | Sum of within-bucket maximum-radius ranges. |
| growingpains_triplehitbeat | eb_shell_sustained_mean_radius [4410,5130) | Eight-bucket mean pooled mean radius. |

The selection receipt is `20261201_eb_regime_selection/shell_radius/selection_proposal.json`. Expanded CPU owner
controls for canonical and the existing branch inputs are in `20261201_eb_expanded_controls/`; the corrected Deep Light
control has its own receipt. Positive payloads and arena writes are prerequisites, not isolated visibility. The bounded
native controls in `20261201_eb_expanded_native/coverage_receipt.json` pass for canonical and all four distinct
branches. Canonical draws 32 original inputs; the other cases each draw 2,631, hashing only their selected 12 inputs.
All use the same preselected Vulkan runtime/module and complete clean teardown. Their wall times are
2.519/41.937/25.525/21.674/22.262 s; the redundant Sunlit Surface control is retained as CPU evidence and was not
redrawn. The lead admits the material. The initial complete reference set, deterministic repeats and comparison now
pass. The accepted 114.25 s EB L cost is not an optimisation target; physical cadence remains a separate hold.

The complete set has thirteen L cases (22,125 input entries) and five P cases (6,895 selected readbacks). Capture took
2,135.1 s and comparison 1,654.1 s. All fifteen fresh native children drew every original prefix input, reported no
stop/error and completed clean teardown. All L entries and P readbacks compare identically. The references are
`extruded_bubble_L.json.xz` (400,588 bytes, SHA `b26a46a81dae57079bad925d1eb01781392b8f5fb3e082605fd6ef2791d5d359`) and
`extruded_bubble_P_vulkan.json.xz` (58,912 bytes, SHA
`1dc63a24eb945c3606ee5c8780772cfd4818a253c11393be755ab68c472bfb5c`).
`20261201_extruded_bubble_high_capture/acceptance_receipt.json` binds current material/fixture/settings provenance and
all child reports. The sibling `key_migration_receipt.json` records removal of eleven obsolete keys per layer after
comparison, including the superseded light-type-0 identity. Admitted entry mappings retain identical before/after hashes
and raw pre-migration files remain evidence; no reading was changed or recaptured.
`20261201_extruded_bubble_high_compare/reactivity_baselines.json` owns comparison. Routine work selects only the
affected case/layer (§18.1); intentional replacement follows §11.1.
