# Voice Boost review, 31 December 2026

**The balance correction landed in `96517604d`, merged as `9b338ba82`.** The [Windows build](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/52864676100) and [Linux build](https://github.com/Basjohn/ShittyRandomPhotoScreenSaver/actions/runs/52864681847) passed. The six installed module directories matched the artifacts and the 29 measurement and player tests passed on Windows. The remaining priorities are a separate power control and keeping instruments from taking the singer’s place.

**The switch works. The slider needs a native amount.** At `b6404994c`, passing `voice=0.5` to the engine gave exactly the same samples as full boost across 100 seconds of Stella. The Python parser takes a truth value and `Wishes::voice` is a boolean. Keep that switch. Off must bypass the lift and its compensation completely. The slider should control strength only when On.

## What I heard and measured

I played six local MUSDB18 mixes into the Windows engine's memory output at 48 kHz, with track gain and no EQ or Night Mode. I measured the first 100 seconds of each as a separate track. I listened to paired six-second excerpts from each output, then repeated four comparisons with shuffled order and matched mono RMS. The listening copies were mono at 16 kHz. They help judge the balance and attacks, but cannot establish stereo width or high treble. No speakers, system capture or device processing were involved.

| Mix and start | Listening observations on the original | Original On − Off (LU) | Revised On − Off (LU) |
|---|---|---:|---:|
| Clara Berry and Wooldog, Stella, 72 s | Sustained notes come forward more than the breaths. Piano accents also change in a passage without singing. | +0.66 | +0.81 |
| ANiMAL, Easy Tiger, 78 s | Speech cuts through more clearly. The snare and kick recede, particularly on their own. | +0.60 | +0.82 |
| Young Griffo, Blood To Bone, 32 s | The long vowel stands out against the picked guitar. | −0.06 | +0.40 |
| Signe Jakobsen, What Have You Done To Me, 84 s | The voice is already close. The added edge on the higher notes feels excessive. | +1.46 | +1.37 |
| A Classic Education, NightOwl, 15 s | Little separation between the sustained vocal and the other layers. The overall sound is softer. | −1.23 | −0.22 |
| The Districts, Vermont, 68 s | The forceful vocal dominates. Much of the difference shrinks when levels are matched. | +2.78 | +2.31 |

Numbers are stereo three-second K-weighted windows stepped by one second, using `tools/smp_sound_picture.py`. Strong singing means mean isolated vocal power above 10% of its peak one-second power. These are changes in the **whole mix**, not measurements of vocal isolation. Where the vocal stem was below 0.01% and the mix above −42 LUFS, Easy Tiger lost 3.10 LU in the median of four overlapping windows. Blood To Bone lost 1.29 LU over 61. Short samples cannot establish album-wide behaviour.

## What changed after listening

I compared the rebuilt audio against the original, matching the dry references so the gain change remained audible. The kick and snare sit closer to the vocal in Easy Tiger. The higher notes in What Have You Done To Me sound less pointed. Vermont still has a very forward vocal. In the same low-vocal windows the median change improved from −3.10 to −1.13 LU in Easy Tiger and from −1.29 to −0.28 LU in Blood To Bone. No rendered sample reached full scale across the six revised tracks. Easy Tiger peaked at 0.9993, so retain the limiter. These observations do not rule out intersample peaks.

## Balance and steadiness

The original 3.8 dB cut applies even to bass below the vocal range whenever a line is present. Reducing that cut alone also makes the sharp voice louder. The correction reduces the cut to 1.5 dB, the harmonic lift from 9 to 5.6 dB and steady lift from 2 to 1.1 dB. That approximately halves the added amplitude. A fully selected centred harmonic goes from +5.2 to +4.1 dB net. Unselected bass recovers 2.3 dB. No new analysis, filters, buffers or per-frame decisions.

Keep the phrase smoothing. In the earlier 30-song held-out evaluation the median forward shift was 2.3 dB but mean pitch error remained 26.8%. A stronger pitch-driven boost risks emphasizing instruments.

## Why a simple threshold is unsafe

I used the 30 work songs with separate stems. For every whole second I took the median of the 50 native confidence values. A sustained sung second has five consecutive seconds centred on it with vocal power above 1% of that stem’s peak one-second power. A sustained instrumental second has five seconds below 0.01% with the mix still above 1% of its own peak. Neighbouring observations overlap.

Confidence reached 90% in **66.1% of 1,362 sustained instrumental seconds** and 91.0% of 3,527 sustained sung seconds. It measures harmonic evidence. An instrument can supply that evidence too.

For a conservative trial I set each cutoff at the first percentile of sustained singing on 20 work songs. These are the results on the other ten work songs, ordered by the hash of their name. This is an exploratory split within the work material. The separate evaluation set stayed closed.

| Proposed signal for reducing the lift | Instrumental seconds found / 446 | Sung seconds wrongly flagged / 1,041 | Other active vocal seconds wrongly flagged / 493 |
|---|---:|---:|---:|
| Native confidence | 112 | 10 | 7 |
| Relative stereo centre energy | 3 | 0 | 0 |
| Centre energy and native confidence | 81 | 1 | 1 |
| Both, requiring five consecutive low readings | 47 | 0 | 0 |

The combined score adds the relative mid-to-side level in 250–4,000 Hz to 20 log10(confidence + 0.05). It uses a three-second maximum of the centre signal relative to the track’s 90th percentile. The last rule still flagged nine strong vocal seconds on the first 20 songs and caught only 47 of 446 instrumental seconds on the other ten. No gate was added to playback.

**Recommendation.** Keep the stable lift. Prioritize the listener’s strength control over automatic suppression. The next worthwhile detection experiment should distinguish the recurring lead instrument from the singer across similar sections, using isolated stems only for scoring. Reject any change that loses phrase attacks or adds noticeable gain jumps. Compare with the five-second rule above and include mono and wide voices.

Local evidence lives in `.artifacts/evidence/media/beat_map/20261231_clocks/` (`edges.py`, `edge_results.py`, `confidence.py` and `confidence_results.py`).

The [revision 8 beat-map comparison](Beat_Map_2026-12-31.md#what-to-test-next) found changes on three full mixes. Include *Sing With Me* around 198 seconds when checking the next revision.

## A later Settings control

1. Add a separate finite strength in the range 0–1 to the sound command, state and native wishes. Keep the switch authoritative. At zero, bypass the effect. At full strength, reproduce the accepted On sound. Keep song measurements independent of the listener's preference.
2. In `native/audio/src/sound/lift.cpp`, scale both additive gains together. In `engine/engine.cpp`, scale the cut in dB by the same amount. Preserve `Reel::levelAt` and the corresponding line transition. The two must follow the same audio position. Scaling only the residual in `Finish::curve` would leave the full cut behind.
3. Smooth and coalesce slider changes. A manual switch can respond quickly. A newly measured, changed or removed line must still glide for four seconds. Check `Reel::change`, cue comparisons and the ready audio in `Finish` so a new amount cannot use old gain or stale samples. Reuse the existing lift and keep the separate visualizer feed dry.
4. Check exact bypass, intermediate monotonicity, rapid reversals, late data, track joins, seeking, EQ, Night Mode, peaks and unchanged visualizer samples. Compare matched and unmatched excerpts. Keep the slider work separate from the balance correction.

The ordinary measurement pass still derives the voice line even when playback bypasses Voice Boost (`native/audio/src/measure.cpp`). Disabling playback processing does not disable song analysis. Off, omitted, and On without a line gave bit-identical baseline output on Stella, Easy Tiger and Vermont.
