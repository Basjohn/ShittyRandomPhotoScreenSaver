# Fast Reactivity Baselines (native Vulkan only)

**REJECTED (operator, 30 Nov 2026): do not use.** "Your reactivity method proposed is awful. EB does not need to run that long and we only run the full songs in tooling etc not through these methods. We already had a better method of using an additional 5s from the middle of the song with dynamics on." Kept only as the record of the rejected proposal until the method is rewritten from the existing one.

Status: the method, written 30 Nov 2026 after the recordings were lost and the long baselines proved too slow to
redo. The tools do not implement it yet (the changes are listed at the end). Owner of the current store and its
rules: `Native_Parity_And_Timing_Proof.md` section 6.

## Why

A stored baseline is only as fast as its proof: every optimisation compares against it, and a full Bubble compare took
16 min, Extruded Bubble's about 65 min. The stored runs are whole 60 s songs, drawn on OpenGL (twice for a capture)
as well as Vulkan. That is too slow to run on every mode, so most modes have no stored set at all.

## The method

1. **Native Vulkan against native Vulkan, nothing else.** The reference is the native core on Vulkan before the
   change; the proof is the native core on Vulkan after it. No Python renderer, no OpenGL. Vulkan is the default
   backend. OpenGL is a fallback and is checked only by a change that touches it.
2. **Two layers, as now.** L: per-input digests of what reached the core (record, settings, card, blocks, geometry).
   This is the reactivity: whether the music drove the same state. P: each drawn frame's Vulkan readback hash. This is
   the fidelity. L and P need byte identity.
3. **Short drawn windows, full logic.** Each accepted take keeps its full logic run, and only short windows are drawn
   and hashed in P (about 10 s each).
4. **Four windows per mode, chosen from the music.** They are picked from each take's own music envelope (RMS,
   30-150 Hz energy, spectral flux), not hand-picked seconds, and stored with the set:
   - the first sound after the take's silent start;
   - the quietest musical passage;
   - the densest kicks or onsets;
   - a sustained loud passage at least 30 s into the song.

   Together these cover the cases where reactivity has broken before.
5. **Each take is pinned by its content.** The set stores the sha256 of each recording. A re-recorded take with the
   same name is refused as a different recording, never reported as an unexplained mismatch.

## Dynamics: why windows cannot be cut out cold

The state at second 40 depends on seconds 0-40. Through the pipeline:
- presence is loudness over its own 6 s running level;
- passage intensity is eased over about 1.5 s;
- onsets are measured against the transient bus's adaptive threshold;
- Dynamic Floor (where a preset turns it on) learns an average that drifts through the song.

Through each mode, history accumulates too: Bubble's population, wake and ghost; Extruded Bubble's chains; any
mode's smoothing.

So:
- **The logic always runs from the take's first frame.** It is cheap next to drawing, and it is digested in L the
  whole way. A window is only where P draws and hashes. It is never a new start.
- **A mode whose frame reads an earlier frame** (a feedback or history texture) also draws a short pre-roll before
  each window and hashes only inside it. Each mode's entry records whether it has frame feedback and how long its
  pre-roll is.
- **One window sits 30 s or more into a song,** on a sustained passage. Continuous play is where adaptive or
  normalising responses failed before: kicks went muted mid-song while the opening looked fine.
- **The silent start differs between takes** (the blank or audible first second). The windows are found in the take
  itself, so a re-recorded take gets new windows and a new baseline, by design.

## Every mode, with a budget

Every mode with a native route gets a stored set: `native_record_identity.MODES`, which today is bubble, devcurve,
extruded_bubble, extruded_spectrum, oscilloscope, shockwave_grid, spectrum, sphere and waveform_ribbon. Each set
uses four of the operator's takes, chosen for what that mode reacts to.

Budgets (to be measured when built; these are the targets the tools enforce):
- **Scoped check during an optimisation:** one take, L plus its windows' P, at most about 1 min.
- **Full set at the end of a mode's optimisation pass:** at most about 5 min.

Measured on 30 Nov, Bubble's L takes 36-40 s per 60 s take, and Vulkan draws a 60 s take in 100-115 s. With
4 x 10 s windows, P becomes about a sixth of that. L is then most of the time, and it is still exact.

Extruded Bubble's L takes 6.5-8.5 min per 60 s take, which no window can fix. Its L cost has its own item: find
where the time goes before its set is re-captured, or run its takes only to the end of the last window.

**A mode's first capture draws Vulkan twice,** to prove its frames are identical run to run on this driver. Bubble's
and Extruded Bubble's are. A mode whose frames are not identical run to run is investigated before it gets a set.
After the first capture, Vulkan is drawn once.

## Re-baselines

The re-baseline rules stay as in `Native_Parity_And_Timing_Proof.md` section 6: a lead decision, with a reason. Due
now: every stored set, because the 30 Nov loss replaced all the takes.

After a driver, Qt or shader-compiler upgrade, every set is compared first. A moved hash is investigated before it is
re-captured.

## Tool changes this needs (not done)

- `reactivity_store.P_APIS`: Vulkan only for every mode. Delete the OpenGL sets and the OpenGL double draw.
- `native_record_identity` and `native_stream_player`:
  - the logic runs from frame 0;
  - P draws only the stored windows, plus each mode's pre-roll;
  - the windows are chosen from the take's music envelope (`waveform_music_response.py`'s `music` trace).
- The store records each take's sha256 and refuses a different take.
- Per-mode entries: the takes, windows, pre-roll and frame-feedback flag. A set for each of the nine modes.
- Extruded Bubble's L cost (above).
