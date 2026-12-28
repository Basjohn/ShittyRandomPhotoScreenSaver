# 07 · HE-AAC: report and plan

## Summary

Written 27 Dec 2026, before any of it was built. Audited the same day: twelve findings, all taken, none refuted; what
each changed stands where it belongs, with its number (`.artifacts/evidence/audits/plans/20261227_he_aac/REPORT.md`).
The words of the operator it follows: "FFmpeg out, HE-AAC, then the player"; "could we still potentially only list radio
and podcasts that are supported eventually?"; and of v2's stereo: "But if we simply use our own methodology instead? We
already have upmixing which is the same concept no?"

**The result.**

- **v1 plays** `[~]` (28 Dec): [what was found on the way](#what-steps-5-and-6-found). Nothing that was read of the
  patents stands in its way any more, in the United States or in Europe.
- **A v2 file plays in stereo** `[~]` (28 Dec), by [a way of our own](#what-step-8-found) (operator: "Our upmix method
  is fine"): each band of its sound lies where the file puts it between the two sides. How wide it is, is missing, and
  the core says so from the opening on. One that becomes v2 only on its way plays in mono and says it at its end.
- **The width waits until 10 December 2028,** when the last of three United States patents on the format's own way ends.
- **Radio can list only what plays.** The open directory names each station's codec, and 85 % need no HE-AAC.

## Index

- [The patents](#the-patents)
- [What could be worked from](#what-could-be-worked-from)
  - [Which of libxaac's files are read](#which-of-libxaacs-files-are-read)
- [What it stands on, and what is new](#what-it-stands-on-and-what-is-new)
- [The order of commits](#the-order-of-commits)
    - [What steps 1 to 4 found](#what-steps-1-to-4-found)
  - [What steps 5 and 6 found](#what-steps-5-and-6-found)
  - [What step 7 found](#what-step-7-found)
  - [What step 8 found](#what-step-8-found)
- [The proof](#the-proof)
  - [How far two decoders may be apart](#how-far-two-decoders-may-be-apart)
- [What the app gains](#what-the-app-gains)

## The patents

Not legal advice. A patent covers the method, whoever writes the code; our own code settles only copyright.

**In Europe the time is over by rule.** A patent ends 20 years after it was filed ([EPC, Article
63](https://www.epo.org/en/legal/epc/2020/a63.html)), and what is already published cannot be patented. v1 was published
in 2003 (ISO/IEC 14496-3:2001, Amendment 1), v2 in 2004 (Amendment 2), and an application may follow its first one by a
year. So what describes them ended by 2025. The 20 years are the rule nearly everywhere; whether a country adds time for
slow offices, as the United States do, was looked up for none but them.

**In the United States** the 20 years grow by every day the office was late ([35 USC
154](https://www.law.cornell.edu/uscode/text/35/154)), so old patents live on one by one. [The
pool](https://www.via-la.com/licensing-2/aac/) asks a licence of every finished product with a decoder. [Its list of the
third quarter of 2026](https://www.via-la.com/wp-content/uploads/2026/09/26Q3-AAC-Patent-List-website.pdf) names 645
United States patents, without saying which part of the family each covers; most are for xHE-AAC, which is not ours.

| Patent | Ends | What every independent claim asks for | Does it meet us? |
| --- | --- | --- | --- |
| **v1, the upper frequencies** | | | |
| 6680972, the basic one; 6708145, 7003451, 7469206, 7483758, 7447631 around it | the last 26 Dec 2024 | | ended |
| 7577570, against aliasing in the simpler filterbank | 10 Aug 2026 | | ended, and we take the full one |
| 7756711 (Panasonic) | 27 Dec 2026 | an upper part whose width follows from two sampling rates | ends before a line is written |
| 7949057 (Panasonic) | 18 Jul 2028 | the file holds the setting of a filter that guesses the upper part out of the lower one | no: v1's file holds no such setting, the lower part is copied upwards |
| **v2, one channel made into two** | | | |
| 7382886, the basic one | 23 Feb 2024 | | ended |
| 8340302 (Philips) | 1 Aug 2027 | the sides are made with the file's measure of how alike they are | the format's way: yes. Places alone: no, that measure is not used |
| 7933415 (Philips) | 27 Dec 2027 | a filtered copy of the sound is mixed in, by that measure and by the level | the same |
| 8311809 (Philips) | 9 Dec 2028 | a delayed copy of every band is mixed into both sides, with narrower bands at the bottom | the same |
| 7583805 (Agere; not in the pool's list) | 30 Jan 2027 | a diffuse sound made by filters is added | the same |
| 7725324 (Philips; not in the pool's list) | 17 Jul 2028 | the file holds the best settings of two filters, one for each side | places alone come nearest here. A level for each band is, taken widely, a filter; but the file holds differences of level and no such settings |
| 8170882, 8983834 (Dolby) | Aug 2027, Feb 2032 | several decorrelators; two packed channels or more | no: v2 has one |

- **How it was read.** The dates and claims are Google Patents' copy of the office's text. For the three that decide v2
  the office's own front page was read, too: it grants 1562, 1710 and 1700 days, and with them the dates above are
  right.
- **Not read:** 501 of the 645, for the site refuses after about a hundred pages and the office shows pictures only. Of
  the 154 granted up to March 2015 18 are missing, most of them Samsung's and VoiceAge's. Of the 491 granted later only
  eight of Philips' nine were read, because v2's three are Philips'. A late one can go back to 2004 all the same:
  Dolby's 8983834 and Philips' 9992599 do and run until 2032 and 2031; both ask for more than one packed channel. The
  office's files, where an owner may have given up a part of the time, were not read, nor what was declared to ISO and
  ETSI, nor who is in no pool, but for 28 patents that were looked up by name.
- **Settled by the operator, 28 Dec:** "We've already cleared the patents", and "Our upmix method is fine". The reading
  is over, nobody takes up the unread dates again, and no release waits for them. The table stays as what was read: the
  format's own stereo for v2 is not built before the dates in it, and ours takes its place.
- **What follows for the code.** Only what the text of 2003 itself says: the full filterbank, and not the later ways to
  save work in it (7711552, 7917561 and their family run until 2027 to 2030). **The built code was held against this
  table** (lead, 28 Dec, `sbr_filterbank.cpp`, `sbr_upper.cpp`): both filterbanks work out all of their bands as complex
  numbers, so there is neither the simpler one nor one that is complex in part; the filter that takes tones out finds
  its weights in the very band it is used on, and no setting for one is read from the file; of v2's part
  only its mark is looked at, and nothing in it is used. What a newer
  encoder puts into the same place for xHE-AAC's tools is skipped. **A way of our own has less cover than the
  format's:** what was published in 2004 cannot be patented later, but a new idea can meet a new patent. 9591425 and its
  family (Philips, filed 2009) hold one that is near: to foretell the difference of the two sides from the one channel.

## What could be worked from

| Source | Its terms | So |
| --- | --- | --- |
| 3GPP's code for the same codec (TS 26.410, 26.411) | [the specification's notice](https://www.etsi.org/deliver/etsi_ts/126400_126499/126410/17.00.00_60/ts_126410v170000p.pdf) allows no use without written permission; it is given case by case, after a form. The code came without another licence that we could find | **it stays closed,** and was not opened |
| The standard, ISO/IEC 14496-3 | sold. ISO's pages refuse an automated reader, so its terms were not read; a search says that they bind it to one reader and restrict its use by machines | not bought. FFmpeg and Apple judge, not the text |
| libxaac, whose tables AAC-LC already has | Apache 2.0, in our notices already | **its code is read for the rules,** none is taken over, and [only part of it](#which-of-libxaacs-files-are-read) is opened. Its tables for v1 and v2 come like AAC-LC's |
| FFmpeg's and Fraunhofer's decoders | LGPL; a licence of its own | FFmpeg judges as a program, neither source is read |
| ISO's test files, as FFmpeg keeps them ([list](https://fate-suite.ffmpeg.org/aac/)) | none stands there, ISO's could not be read | a wish, below |
| Coding Technologies' files for finding out how a decoder takes v2 ([there](https://fate-suite.ffmpeg.org/aac/CT_DecoderCheck/), 16 of 32 KB) | copying allowed, whole and not for money, no change | not needed: Apple's and Fraunhofer's encoders announce v2 in the same ways |

### Which of libxaac's files are read

It serves xHE-AAC too and holds ways that are younger than 2003 (audit, 2). Its files under `decoder/` tell most of them
apart by name:

| Read, for the plain way of v1 | Not opened |
| --- | --- |
| `ixheaacd_env_extr.c`, `ixheaacd_env_dec.c`, `ixheaacd_sbr_crc.c`: the bits and the levels | `ixheaacd_esbr_*`, `ixheaacd_hbe_*`, `ixheaacd_pvc_*`: enhanced SBR |
| `ixheaacd_freq_sca.c`: the borders of the bands | `ixheaacd_qmf_dec.c`, `ixheaacd_qmf_poly.h`, `ixheaacd_sbrqmftrans.h`, `ixheaacd_sbr_dec.c`, `ixheaacd_sbrdec_lpfuncs.c`, `ixheaacd_esbr_polyphase.c`: its filterbanks, the low-power ones among them |
| `ixheaacd_lpp_tran.c`, `ixheaacd_env_calc.c`: the upper half | `ixheaacd_mps_*`, `ixheaacd_ld_mps_*`, `ixheaacd_ps_*`: more channels out of fewer |
| `ixheaacd_sbr_rom.c`: tables | everything under `armv7`, `armv8`, `x86`, `x86_64`, `generic` |

**Opened for step 8 (lead, 28 Dec),** for the levels of v2's two sides and nothing else, at commit `2fbadd57b`:

| File | What of it | What was taken |
| --- | --- | --- |
| `ixheaacd_sbrdec_lpfuncs.c` | the one function `ixheaacd_read_ps_data`, lines 587 to 733. It was found by its name alone; the rest of the file stays closed | the order of the bits |
| `ixheaacd_sbr_rom.c` | in `ixheaacd_aac_dec_ps_tables` the six code books, the steps of the levels (`quantized_iids`, `quantized_iids_fine`) and the borders of the bands (`group_borders_*`, `bin_group_map_*`). Of its other lists the names and the first twelve numbers were seen | those numbers |
| `ixheaacd_env_extr.c`, open before | `ixheaacd_ssc_huff_dec` | how a code book is packed |
| `ixheaacd_ps_bitdec.c` | all of it | nothing that the above does not say: it holds no order of the bits, but how differences are added up and where the steps lie in time |

How that library makes its two sides was not read, and no other `ixheaacd_ps_*` file was opened.

- **The read files hold later ways, too:** `lpp_tran` and `env_calc` each have a low-power one beside the full one, and
  `env_extr` and `env_dec` branches for xHE-AAC. Those branches are not followed: ours has complex bands only and one
  kind of file.
- **The filterbank comes from its definition,** sums of cosines and sines under a window, which the test computes just
  so. Of libxaac only the window's numbers come, since no formula gives them. Its speed comes from the FFT that
  AAC-LC's filterbank has already, our own.

- **Two files that the table does not name were opened, for numbers only, and their numbers are used:**
  `common/ixheaac_esbr_rom.c` and `decoder/drc_src/impd_drc_rom.c`. The 512 pairs of the noise and the window in our
  `sbr_tables.h` come from there, because both files have them as decimal numbers. They are v1's own: the permitted
  `ixheaacd_sbr_rom.c` has the same window to 2⁻³¹ and the same noise, rounded to steps of 2⁻¹¹ (compared on 27 Dec).
  `ixheaace_sbr_rom.c` and `ixheaace_huffman_rom.c` were looked into as well, and nothing of them is used. No code was
  taken from any of the four.

**Allowed by the operator (27 Dec),** as the files of Monkey's Audio are: fetched by GitHub's machines for the judge,
never kept, never published. Each comes with the sound of the format's own decoder, which is a judge that leans on
nobody:

| File on fate-suite.ffmpeg.org/aac | Size | Its sound | For |
| --- | --- | --- | --- |
| `al_sbr_cm_48_2.mp4` | 195 KB | `al_sbr_hq_cm_48_2.s16`, 5.9 MB | v1, stereo |
| `al_sbr_cm_48_5.1.mp4` | 509 KB | `al_sbr_hq_cm_48_5.1_reorder.s16`, 18 MB | v1, six channels |
| `al_sbr_sr_48_2_fsaac48.mp4` | 159 KB | `al_sbr_hq_sr_48_2_fsaac48.s16`, 4.5 MB | the upper part without a doubled rate |
| `al_sbr_ps_04_new.mp4`, `al_sbr_ps_06_new.mp4` | 28 and 55 KB | `al_sbr_ps_04_ur.s16`, `al_sbr_ps_06_ur.s16`, 0.8 and 1.7 MB | v2: our mono, and later the loudness of each side |

Fetched once by the lead on 27 Dec, for `native/audio/tests/outside.json` at steps 5 and 6. The copy lies in
`D:/Temp/Scratch/SRPSS/scratch/he_aac_published/` and is deleted when step 7 is merged:

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `al_sbr_cm_48_2.mp4` | 199,678 | `7e7c0390c950eda21775d1a193e05ee703257bed85602884e7d30a8b3c65be90` |
| `al_sbr_cm_48_5.1.mp4` | 521,392 | `c49bf6c206e015b26f34d109693ac11e2434edebc321462c75b254d27a49ccf5` |
| `al_sbr_hq_cm_48_2.s16` | 6,176,768 | `30e39d88a75e0193d1f3a2cf1c4f15e151f96a86d27dd975ac0508a9871af264` |
| `al_sbr_hq_cm_48_5.1_reorder.s16` | 18,530,304 | `f85953ca3126ba96ca5c7b86848bbcf1bc5cfbbf22f11e9d8098937bc0424516` |
| `al_sbr_hq_sr_48_2_fsaac48.s16` | 4,702,208 | `701c77b384ec8261dea54ef65632e3db7405366f73c70d1bb7827e993240c8a0` |
| `al_sbr_ps_04_new.mp4` | 28,612 | `f5b3271f340162096a153a87e8b67c7e1b69f5c3198a6c6e525daa86ca548bb9` |
| `al_sbr_ps_04_ur.s16` | 868,352 | `3079ef561ce89d44b4288c8889ffc36e53eb46c25790e4fc2ac044bbf1d1743b` |
| `al_sbr_ps_06_new.mp4` | 56,598 | `19d241d01cc3490a133ade50f3dec58d2872ada855cf0d0f954102e774cd9841` |
| `al_sbr_ps_06_ur.s16` | 1,736,704 | `740ea4371031c220c6df7d86c7cf3a412d20e032da420f918c601a438c57bdb7` |
| `al_sbr_sr_48_2_fsaac48.mp4` | 162,872 | `d0b286c5f9bdb47ee1722ab64775cc507de27744c6a21143ce41fc7410cdbceb` |

Without them v1 is still judged: by FFmpeg, on the files of three encoders.

## What it stands on, and what is new

The lower half of the sound is an AAC-LC song at half the rate. All of [our
decoder](06_Audio_Core_Design.md#aac-a-decoder-of-our-own) stays as it is; the upper half lies in the fill element
behind it, which today only tells us to refuse. New are, for each channel:

| Part | What it does | Where |
| --- | --- | --- |
| Reading | the header, where in time and in which bands the levels stand, the levels themselves by ten code books, the noise, single tones, and a checksum where the file has one | `sbr_data` |
| Bands | the borders of the bands, by the format's formulas from the header | `sbr_bands` |
| Filterbank | 32 bands out of the finished lower half, 64 bands back into sound at twice the rate | `sbr_filterbank` |
| Upper half | copies lower bands upwards, takes their own tone out where the file says so, brings each to its level, adds noise and tones | `sbr_upper` |
| v2's part | how much louder one side is, for each band and several times in a packet, and the two sides made by it; what it says of the width is read past | `sbr_places` |

- **The noise is a table and no chance,** so the upper half can be compared sample by sample. Only where the lower half
  itself holds noise that the decoder draws is that not so, and what is copied upwards from there is as free as it is
  (audit, 9): those places are judged [as AAC-LC's are](06_Audio_Core_Design.md#12-proof-and-licences).
- **A packet leans on more than the one before it** (audit, 4). What is carried, and what a jump does about it:

  | Carried | How long | A jump |
  | --- | --- | --- |
  | the overlap of the lower half, the memory of both filterbanks, the last bands to copy from, the last four steps of the smoothed gains | less than two packets | the run-up brings it back |
  | the strength of the filter that takes out the lower half's own tone | each packet keeps a quarter of the older one, or a tenth | gone behind sixteen packets, as far as a 32 bit float can tell |
  | levels told as differences in time | until some stand alone; the format sets no limit | the same behind the first that stand alone. Until then the upper half is empty |
  | the place in the noise's table | from the last change of the header on | counted from the packet's place, which is the same |
  | the phase of the added tones | four steps, and a packet has 32 | the same in every packet |
  | the header | until another one comes | the codec keeps each header with the packet it came in; there are one or two in a song |

- **So a jump is exact** where the header has not changed and the levels stand alone within the run-up. It is 48
  packets, [measured on the encoders' files](#what-steps-5-and-6-found). Elsewhere the upper half may differ for a
  moment. It never leaves a gap and never calls a sound file damaged, because the lower half stands by itself. The
  search compares exactly this and nothing more.
- **Both readers take the run-up from the codec** (audit, 3). A test jumps in an ADTS file whose header is rare.
- **What is damaged costs only itself** (audit, 5). A packet is damaged where its lower half is, by AAC-LC's rules. An
  upper half that makes no sense, ends beyond its element or leaves more of it than the fill to a byte is left empty,
  and the lower half plays. A header counts only when it comes in a packet that was read to its very end. It is never
  dropped: another one takes its place.
- **Who doubles the rate** (audit, 6). A description that says so decides alone. Where it does not, the readers hand
  over the first five packets instead of two, and two of them must have an upper half that was read to its end; of a
  file with one packet, that one. So one damaged packet decides in neither direction. A packet that comes before the
  first header counts, too, though nobody can read its upper half yet. Before the first header the upper half is empty,
  and the rate is the full one from the start.
- **An upper half that appears in a stream already playing,** as when a radio station goes over from a talk to music:
  two packets in a row must have one. Then the part ends before the first of them, and a new one opens there at twice
  the rate, [as in every song of several parts](06_Audio_Core_Design.md#a-song-of-several-parts). It is opened one
  packet early, so that nothing is missing at the join. The other way round nothing needs to change: the upper half is
  empty. **Not built:** it needs a way from the codec back to the reader, and only radio has such a stream. Until then
  the lower half plays, and the song's end says so, in both readers. The same holds for v2 that shows only later: it
  plays in mono and says so.
- **Which unit a file counts in** (audit, 10) is seen from the track's own units beside the rate that is heard. Equal:
  all of its counts are full ones. Half: Apple's way, table, last packet and iTunes' note count in the lower half's rate
  (the kept `he_aac.m4a`: 57 packets of 1024, and the note says 2112 + 55,125 + 1131, together the same 58,368), and all
  of them are scaled. The table's times are kept in both cases. The new filterbank delays the sound as well, by 962
  frames, and [who counts that](#what-steps-5-and-6-found) was measured. A fault here would be heard as a click or a gap
  at a join.
- **Where the rate is not to be doubled** (a lower half above 24 kHz that says so), the same filterbank gives 32 bands
  back.
- **Refused as before:** packets of 960 frames (digital radio), coupled channels, xHE-AAC, each with its name.

## The order of commits

Each touches the AAC decoder, its readers and its tests only. **Steps 1 to 7 are built, audited and judged on both
systems,** and step 8 is built and judged. Steps 1 to 4 (28 Dec, `ba4d8de3b`: runs 52191085027 for Windows and
52191089258 for Linux, with the memory checker and all 672 controls), steps 5 and 6 (28 Dec, `1e7dab641`, after the
audit: runs 52232180278 for Windows, 354 files, and 52232186226 for Linux, 475 files, with the memory checker and all
702 controls). Five files of Linux' encoders had broken a limit of the judge's; it was [FFmpeg's
rounding](#the-five-files-in-which-loud-music-stops), and no fault of ours. Step 7 is built and judged on both systems
(28 Dec, `90c04f1c8`: runs 52251056871 for Windows, 356 files, and 52251063173 for Linux, 477 files, with the memory
checker and all 708 controls). Step 8 is built and judged on both systems (28 Dec, `2198cc192`: runs 52310362141 for
Windows, 374 files, and 52310369983 for Linux, 495 files, with the memory checker and all 739 controls); its audit is
still to come.

- [x] **1. The judge first.** Three kinds instead of one: `he_aac` in stereo and more channels, `he_aac_mono`, for which
      FFmpeg may give two equal sides, and `he_aac_v2` (audit, 1 and 8). Beside Apple's and Fraunhofer's encoders comes
      libxaac's, pinned as its tables are, if its program builds on the runner: v1, v2, mono and six channels. Its
      decoder is no judge, because the rules were read in it. All these files are still refused at that point, and the
      judge must say so. *Found:* libxaac's encoder builds on the runner and makes all six kinds; 27 files of the three
      encoders are refused.
- [x] **2. The filterbank alone.** Both halves behind each other must give the sound back, as well as the format's own
      window allows; the figure is computed from the window first. Each half is held to the plain sums. No packet is
      read yet. *Found:* 1.7 × 10⁻¹³ of full scale from the sums; the sound comes back within the 0.0026 that the window
      alone allows.
- [x] **3. The reading.** Packets are drawn at random with every tool in every mixture, as for AAC-LC, and read back; a
      wrong checksum, a border outside the band and a code that does not exist leave the upper half empty and nothing
      else. *Found:* all 81,129 headers that can be divide the bands as the formulas do. Of 13,160 damaged packets 9,327
      were refused whole; the others made sense by chance and stay within what a packet can say.
- [x] **4. The upper half.** The same random packets against the formulas written down plainly in the test, slow and in
      float64. And the test program writes them as ADTS files, which FFmpeg unpacks: the one judge that shares nothing
      with us (audit, 9). The limit is computed and written down before our decoder is measured. Still nothing reaches
      the player. *Found:* 1.4 × 10⁻¹² of the loudest from the formulas, and all 54 songs [agree with
      FFmpeg](#how-far-two-decoders-may-be-apart).
- [x] **5 and 6: v1 plays** (audit, 1). The two counts of time in both readers, with the length, the join, the jump and
      the first five packets, and the refusal goes. The judge compares samples, in stereo, mono and six channels. **v2
      stays refused** with a sentence of its own where the description announces it or at least two of the first five
      packets do. Later ones are played in mono, and the song's end says that it became HE-AAC v2 on its way.
- [x] **7. v2 in mono.** The state and the measurement get the field `not_played`, `"stereo"` here and empty elsewhere
      (audit, 11). It is known from the opening on and is never a fault nor how a song ends; Settings' check of a mail
      sound can say it, too. The ABI rises. The mail sound and every speaker get such a song like any mono one. **The
      next release waits for this step,** not for 6, because a mail sound in v2 is heard today. With it goes a side
      defect of every AAC file: while it plays, `next()` (`containers/mp4_file.cpp`) loads a packet as large as the
      file's table claims, up to the file's size; the look at the first packets stops at 6,144 bytes already.
      [What was found](#what-step-7-found).
- [~] **8. The places, by a way of our own** (operator, 28 Dec), after 7. The field says `"width"` instead of
      `"stereo"`, the ABI rises, and the core gives the number of its way of measuring (audit, 12). [What was
      found](#what-step-8-found). Left are its audit, and that it is heard beside the mono before it lands.

### What steps 1 to 4 found

- **In five places ours differs from FFmpeg on purpose, and Windows' own decoder takes ours in all five** (28 Dec). The
  drawn songs for FFmpeg leave them out (`usual` in `UpperTools` and `Tools`). The standard was not read.

  | Where | Ours | FFmpeg | Songs that then differ | Windows' decoder |
  | --- | --- | --- | --- | --- |
  | the last piece that is copied is too narrow and falls away | the piece before it counts up to the top for the limits, so every band has one | the limits end where that piece ends; what lies above is empty, or of another level | 4 of 54 | ours in 36 of 36 songs, see below |
  | another header divides the bands anew, while tones go on until a sudden sound | a tone goes on if one sounded in the same band | another choice | 4 of 54 | 48 and 61 dB below the sound from ours in two songs, 0.2 and 7 dB from FFmpeg's |
  | a pair whose file says "all bands mixed", and in it bands where one side is told by the other (the lower half: AAC-LC does the same today) | the second side keeps its sign | it has the other sign, equally loud | 27 of 54 | nearer to ours in all 49 packets where the two differ, exactly ours in 33, exactly FFmpeg's in none; in plain AAC-LC files |
  | a coupled pair under a header with fewer bands of noise than one before, and later as many again | each side remembers the last mode of its own filter for the bands that waited | the second side takes over what the first one remembers | 5 of 270, none of the 54 | 38 to 56 dB below the sound from ours in all 83 packets that can tell, 9 to 20 from FFmpeg's |
  | v2's levels, told as differences in time behind a packet with another number of bands | ten bands are two of twenty each, and a band that the packet before did not have begins in the middle | the old levels go on by the bands' numbers, and one that was not told keeps an older level | none of the 18 of v2, whose number stays the same; no encoder's file here has it | ours in the files [made for it](#what-step-8-found) |

- **How the fourth was settled.** 36 pairs up to 48 kHz over a plain lower half, in which the two sides remember
  different modes. Windows leaves the upper half of many packets out, why is not known, so only packets count whose
  other side it gives like ours. In eight more it is neither like ours nor like FFmpeg's: there it had left out every
  packet that tells the old mode, and its sound is that of a filter that begins anew, to 45 dB and more.
- **The limits' last edge was wrong until 28 Dec** (audit of steps 1 to 4, finding 1): ended below the top as FFmpeg's,
  in 52,375 of 969,231 headers. Two cures fitted. Songs were drawn in which they differ, and Windows' own decoder, which
  reads mono up to 48 kHz, took ours in 36 of 36: where they differ it lies 16 to 56 dB below the sound from ours, and 7
  to 17 dB from the other cure. In 48 more headers the limits already ended at the top and only one inside was too many;
  FFmpeg has that fault too, and Windows is ours in 16 of 16 songs. The drawn songs for FFmpeg leave out just the
  headers for which its rule gives other limits.

- **What a new header changes and what not.** Where it divides the upper half anew, the noise's table begins again, but
  the tones go on turning. The strengths of the filter that takes tones out outlive it, too: bands that the new header
  does not have only wait. A jump **onto** such a packet must still count it as new, or the noise begins in the wrong
  place.
- **A fill element whose first four bits are 0xB** is read on by FFmpeg as more payloads behind it. The drawn songs have
  none. Step 5 decides how our reader takes several payloads in one element.
- **AAC-LC is what it was,** though its transform now lies in a file of its own, for both filterbanks. 202 files of
  every rate, tool and arrangement give the same samples to the bit as main's core, noise and jumps included, and in the
  judge the 121 files of the encoders have the same errors as before. What one costs is the same within the
  measurement's 1.3 % at the module's own optimisation (`-O3`). At `-O2`, which only a trial by hand uses, the transform
  is 5 % slower.
- **The upper half's checksum has no judge but our own test.** Nobody has tried whether FFmpeg minds a wrong one.
- **What the drawn songs do not have:** v2's part, a packet without an upper half, and a header that comes late. Our own
  tests have the last two. And in the lower half window shapes in an order that the standard forbids, and pulses in
  bands that are not there: decoders need not agree on them. AAC-LC's own tests have both.

### What steps 5 and 6 found

- **The two counts.** iTunes' note leaves out the 962 frames by which the upper half's filterbank is late (481 where the
  rate is not doubled). Whoever believes it as it stands, as FFmpeg does, begins 22 ms late and loses as much at the
  end. Ours begins and ends with the original, to the frame:

  | What the file says | What is added |
  | --- | --- |
  | iTunes' note, in either count | 962, at the beginning and to the end that the table tells |
  | an edit list, and everything counted in the lower half's frames | the same: it is iTunes' way, too |
  | an edit list in frames of the whole sound | nothing: its writer has measured the finished sound |

  Proven on Apple's files and on files that FFmpeg's own writer made of their packets, in both counts, with an end told
  by the table and by the edit. fdkaac counts as iTunes does, in its note and in its edit list, mostly in the lower
  half's frames. Its delay is 5,056.8 frames, and in units of two it says 4,096 beside the filterbank's, so ours begins
  1.1 to 1.3 frames early there, at the end as well, and no further from the truth than the file. With fdkaac's own
  option `--include-sbr-delay` the delay is in the number already, and nothing in the file says so: such a song loses
  its first 22 ms. FFmpeg's libfdk files count whole frames and are right.
- **The run-up of a jump is 48 packets,** 2.2 seconds at 44.1 kHz. So many the hungriest packet needs before it, to be
  the same to the bit:

  | Files | Packets |
  | --- | --- |
  | Apple's, three files | 15 and 16 |
  | the published ones: stereo and six channels, not doubled | 23, 38 |
  | fdkaac's, sixteen files, one of them of 30 seconds | 12 to 18 |
  | libxaac's, six files, one of them of 30 seconds | 4 to 10 |

  A file that needs more would have a dull moment behind a jump, no gap and no wrong sound. The judge jumps to fifty
  places in each file and tells the need of each.
- **What it costs** (the module's own optimisation, one core of the operator's machine while it was in use):

  | | a minute of sound | to open | a jump, the longest |
  | --- | --- | --- | --- |
  | AAC-LC, stereo (Apple, 44.1 kHz) | 77 ms | 0.07 ms | 0.06 ms, 0.10 |
  | HE-AAC, stereo, the same music | 162 ms | 0.05 ms | 2.8 ms, 5.9 |
  | AAC-LC, six channels (Apple, 48 kHz) | 200 ms | 0.13 ms | 0.17 ms, 0.26 |
  | HE-AAC, six channels (published) | 438 ms | 0.07 ms | 14.5 ms, 16.7 |

  So a song of four minutes is measured in 0.65 seconds of a core, and playing takes a quarter of a percent of one, in
  six channels three quarters.
- **AAC-LC is what it was,** once more: 202 files, and 1,536 that were damaged, give the same samples as before and the
  same words. None of them is taken for HE-AAC. A jump in an ADTS file goes back one packet now instead of two and costs
  0.075 ms instead of 0.105. The test noticed a fault on the way: five packets were asked what an encoder leaves behind
  each, and one of them that happened to end cleanly made damage of all the others.
- **What a user hears of a damaged file.** A damaged upper half: its packet is dull for 46 ms. A damaged packet: that
  one and the two behind it are silent, 139 ms, faded out and in. One that is far too loud: four. If the packet with the
  only header is lost, the song stays dull until the next header.
- **What a file may say oddly.** A second rate in the description that is neither the lower half's nor twice it counts
  as twice, which is right for the packets; FFmpeg does so for most such numbers, and for some it plays noise. Two upper
  halves behind one element: the last counts. No encoder writes that, and FFmpeg mixes both into nonsense, so nobody can
  judge it.
- **One place is beyond the limit for single samples:** the published song in six channels, 2⁻¹⁸·⁶ against 2⁻¹⁹, in 29
  of its 9.3 million samples. They lie in three packets, in bands copied from a tonal one whose tone was taken out: the
  good reason that is known [below](#how-far-two-decoders-may-be-apart). The limit stays. That song is held to the sound
  of the format's own decoder instead, and to FFmpeg's in every band. Just there a band that is half a decibel too loud
  in one packet and one channel is noticed by both, by six times what may differ and more, and so is one sample of
  delay.
- **The search that learns** tried 211,000 files in ten minutes and found nothing. A fault that was planted it found 102
  times in one.

### What step 7 found

- **When a file counts as v2:** its description says so (kind 29, or the mark 0x548 behind it), or two of its first five
  packets have v2's part; and it has one channel. A description is believed even if no packet has shown the part yet. A
  file that calls itself v2 and has two channels is played in stereo, whole, and says nothing.
- **What said it until [step 8](#what-step-8-found):** `not_played` was `"stereo"` in the engine's state as soon as the
  song was open, and in the measurement; else it was empty. The ABI was 17. Settings said it once, in the warning popup
  that is there already, when a mail sound was picked: "This sound will be played, but the same on both sides: the file
  stores its stereo in a way that is not supported yet." The sound was taken. A file that shows v2 only later, as the
  two published ones do, has no `not_played`; the sentence at its end tells of it, as before.
- **Our one channel is FFmpeg's,** sample by sample, once the mark of v2's part is crossed out in a copy of the file,
  and it has the power of the two sides that FFmpeg makes of the file itself. Six files:

  | File | Mean, furthest from FFmpeg's one channel | Beside the two sides: at a moment, in a band of the song | Packets before a jump |
  | --- | --- | --- | --- |
  | Apple, 32 kbit/s | 3.0 × 10⁻⁸, 3.9 × 10⁻⁷ | 1.00 dB, 0.11 | 13 |
  | fdkaac, 24 kbit/s, MP4 | 2.2 × 10⁻⁸, 2.4 × 10⁻⁷ | 0.78, 0.10 | 14 |
  | fdkaac, 32 kbit/s, ADTS | 2.0 × 10⁻⁸, 3.0 × 10⁻⁷ | 1.37, 0.06 | 15 |
  | libxaac, 32 kbit/s, ADTS | 2.3 × 10⁻⁸, 4.2 × 10⁻⁷ | 1.84, 0.09 | 8 |
  | published, `ps_04` | 1.3 × 10⁻⁸, 6.7 × 10⁻⁸ | 0.54, 0.15 | |
  | published, `ps_06` | 1.3 × 10⁻⁸, 7.5 × 10⁻⁸ | 1.48, 0.49; the same beside the format's own decoder | |
  | allowed | 4.8 × 10⁻⁷, 1.9 × 10⁻⁶ | 3.02, 0.75 | 48 |

  fdkaac's and libxaac's files are made by Linux' runner only. Apple's begins and ends 0.12 frames from the original,
  fdkaac's MP4 half a frame early at both ends. The measured loudness is FFmpeg's within 0.0001 LU.
- **Where the two limits come from.** 3.02 dB is the most that the format's mixture of a sound with its copy can add at
  one moment. 0.75 dB is half of the smallest step of a level. Both were written down after the first figures were seen;
  the three files of the runner came later and lie within them.
- **A rest is no fault.** The late copy still sounds in the two sides when the one channel is silent already, and until
  28 Dec the judge took that for a hole in ours: in three of four songs that were drawn with a rest of one to two
  packets. Now it looks behind a sound that stops in pieces of 256 frames. What the two sides have there may be the
  copy: in full up to 1,024 frames late, then falling by 20 dB a packet. In what FFmpeg and the format's decoder play of
  three files it comes 250 to 1,500 frames late. The two limits are what they were.

  | Drawn songs, by the share of the copy in their power | A rest that is refused | A hole of a packet and more | A hole of half a packet |
  | --- | --- | --- | --- |
  | a fifth | 3 of 1,680 | refused in all 1,440 | in 98 of 240; before, in nearly all |
  | half | up to 17 of 40, for a long rest and a copy that comes late | refused in all 1,440 | in 43 of 240 |

  So a false alarm is still possible where the copy is as loud as the sound. The judge tries a hole of one packet in
  every file. The short hole is left to the comparison sample by sample, which has no room for one.
- **No AAC packet above 6,144 bytes is loaded any more,** whatever the table claims: not for the look, nor for the
  lengths, nor while the song plays. It counts as a damaged packet.
- **AAC-LC is what it was:** 202 files and 1,536 damaged ones give main's samples to the bit, and the same words.

**Why the places and not the width.** The operator's thought is right in one half: the file says for each band how much
louder one side is, and splitting a sound by frequency is what [our
upmixing](06_Audio_Core_Design.md#the-speakers-one-stage-behind-the-ring) does. The other half does not carry over. Our
upmixing finds the room in what the two sides do **not** share, and here both come from one channel, so there is nothing
to find. The format makes that room with a delayed copy, which is what the three patents hold. Places alone take equal
steps of frequency, one level for each side and band, no copy, no delay, and do not use the measure of likeness. A
guitar then stands on its side and a voice in the middle, but wide sounds are narrow. The levels are multiplied straight
on; no difference of the sides is worked out first (9591425).

### What step 8 found

- **Such a file has two channels wherever anybody asks** `[~]` (28 Dec). What is still missing is its width, and the
  core says that from the opening on: `not_played` is `"width"`. The ABI is 18. The test player shows it. Settings says
  nothing any more (lead, 28 Dec): a mail sound in v2 is one like any other. A song that shows v2 only later goes on in
  one channel, as before, and says so at its end. In one of the two published ones, `ps_06`, a jump then gives numbers
  up to 0.000003 of full scale away from those of playing there, 110 dB below it: nobody hears that, and it is left so
  (lead, 28 Dec).
- **How it is made** (`sbr_places.cpp`). For each of 10, 20 or 34 bands the file says by how many decibels one side is
  louder. The left side gets that share of the band's power and the right one the rest, in the filterbank that made the
  upper half, and only then does each side become sound. From one level to the next the share turns evenly, like an
  angle, so at every step both sides together have the power of the one channel. There is no copy and no delay, and how
  alike the sides are is read past.
- **What nobody knows lies in the middle:** a packet without an upper half, one whose part makes no sense, and levels
  told as differences to lost ones, until some stand alone. A packet that says nothing of the sides leaves them where
  they are.
- **What encoders hardly ever write was asked with files made for it** (28 Dec): Apple's file with other words about its
  sides, one unusual thing in each copy, so that every decoder plays it. Ours was wrong in both kinds, and no file of an
  encoder had shown it.

  | The file says | FFmpeg and Windows' own decoder | Ours before |
  | --- | --- | --- |
  | that there are no levels, in a packet with several moments or with one before its end | all is in the middle from the first of these moments on | only at the packet's end |
  | levels as differences in time, behind a packet with other steps or another number of bands | the old steps go on. Where the number of bands changes the two do not agree, and ours goes [with Windows](#what-steps-1-to-4-found) | differences to 0 |

- **Three things keep our two sides from the format's,** and the judge measures each by itself, in decibels of a side's
  loudness: in the mean of all bands and moments, at the furthest moment, and in the furthest band of the whole song.

  | File | The width | The way between two levels | The lowest bands | All together |
  | --- | --- | --- | --- | --- |
  | Apple, 32 kbit/s | 0.19, 8.88, 0.41 | 0.01, 0.31, 0.02 | 0.05, 3.66, 0.81 | 0.24, 8.83, 0.87 |
  | fdkaac, 24 kbit/s, MP4 | 0.17, 21.45, 0.19 | 0.01, 0.27, 0.02 | 0.08, 3.94, 0.75 | 0.24, 21.46, 0.73 |
  | fdkaac, 32 kbit/s, ADTS | 0.25, 15.60, 0.39 | 0.03, 0.76, 0.03 | 0.09, 7.06, 1.24 | 0.34, 15.60, 1.63 |
  | libxaac, 32 kbit/s, ADTS | 0.17, 8.06, 0.24 | 0.01, 0.30, 0.02 | 0.07, 3.60, 0.72 | 0.23, 8.05, 0.76 |
  | published, `ps_04` | 0.11, 6.79, 0.51 | nothing | nothing | 0.11, 6.79, 0.51 |
  | published, `ps_06` | 2.77, 29.73, 8.70 | 0.16, 3.40, 1.63 | nothing | 2.85, 29.64, 8.70 |

  The width is what the patents hold: the late copy that is mixed into both sides. The way between two levels is
  straight in the format and turns evenly in ours. And the format cuts the lowest three bands of the filterbank, five
  where there are 34 levels, into finer pieces with a level each, where ours have the mean.
- **How the judge can know that ours are right all the same.** The test program writes each file anew, three times. No
  length changes, and every decoder plays the copies.

  | Copy | What it does not say any more | What is judged on it |
  | --- | --- | --- |
  | ONE | that there are two sides | our one channel, sample by sample, [as in step 7](#what-step-7-found) |
  | ALIKE | how alike the sides are. Then the late copy has nothing to do, and FFmpeg's sides differ in their loudness only | how loud a side of the format's stereo may be at most, and the table above |
  | EVEN | that neither, and each of the lowest bands has one level instead of several (of 34 levels the lowest 17 are one, because the format's pieces reach over into the next band there). Then the format cuts nothing into pieces | **both our sides, in every band of every packet:** what differs from FFmpeg may be no more than [the rounding that step 4 allows](#how-far-two-decoders-may-be-apart). The straight way between two levels is worked out from the file, exactly, and counted in |

  The nearest place lies 4.7 dB below what may differ (Apple's file; fdkaac's 4.9 and 16.1, libxaac's 12.7, `ps_04`
  17.7, `ps_06` 18.6), as near as in the one channel, so the two sides add nothing to it. In every file in which they
  change anything it refuses the sides swapped, every level a band later or a step to the left, the levels of the packet
  before, one level of one packet a step off, one frame late, and one percent quieter.
- **Of the file itself** the core's two sides must be those of the plain formulas but for one rounding of 32 bits, by
  the test's own reading of its packets. That this reading is right is seen in every packet: what is said of the sides
  ends to the bit where the packet says.
- **Several levels of one lowest band are combined by their powers:** each level becomes the left side's share of the
  power, and the band gets the mean of the shares. That is a way of our own, FFmpeg has no such band. The mean of the
  levels in decibels was tried instead (audit, 28 Dec): on the two files it lies 0.007 and 0.011 dB nearer to FFmpeg in
  the mean, and at the furthest moment once 1.0 nearer and once 0.2 further off. No reason to change it.
- **Which of 34 levels lie in which band** the judge sees since 28 December: until then a wrong grouping passed if the
  test had the same mistake. Six of the drawn songs come once more with a level of its own for each of the lowest bands,
  and the filterbank's second band must lie within 0.75 dB of FFmpeg's in the mean of the song. Right it lies at 0.25 to
  0.57 dB; with four levels in the first band and six in the second, for six and four, at 1.10 to 2.99, and that is
  refused in each of the six.
- **What the judge does not see:** which mean is taken, as long as the test takes the same. The formulas hold it: a core
  that took the first level instead of the mean was refused in both files it was tried on. And the first two packets of
  a song, in which FFmpeg's sides rise from silence to the first level, where ours have it from the beginning.
- **Why the copy EVEN was needed.** Until 28 Dec the judge had two copies and made an allowance: so and so much of what
  the pieces of the lowest bands change may be heard in the other bands. One of fdkaac's files was refused in 67 places,
  65 of them in the packet at the end of a rest, some 210 dB softer than the loud one behind it. The allowance was
  worked out for a steady sound; where a loud one begins, the lowest bands are heard in all others for a moment, far
  louder. The file was written anew twice to find that out:

  | Places too far from FFmpeg | As it is | Its lowest bands with one level | All others with one level |
  | --- | --- | --- | --- |
  | with that allowance | 67 | none | 67, the same packets |
  | without any | 1,734 | none, the nearest 4.9 dB away | 1,740 |

  So ours was right, and the allowance is gone, together with the count of places that it left blind. No limit became
  wider for it.
- **What the judge still allows in a v2 file:**

  | What | At most | Where the figure comes from | The nearest that was measured |
  | --- | --- | --- | --- |
  | the one channel beside FFmpeg's of ONE, the whole file | 4.8 × 10⁻⁷ in the mean, 1.9 × 10⁻⁶ at the furthest | [the count of roundings](#how-far-two-decoders-may-be-apart) | 3.0 × 10⁻⁸ (Apple), 4.2 × 10⁻⁷ (libxaac) |
  | the one channel of ONE and both sides of EVEN, in each band of each packet | 60 dB below that band, or 120 dB below the packet's loudest | the same | 4.7 dB less than that (Apple, both times) |
  | the one channel, if it breaks one of these | 20 dB above what roundings make of that very file | [chance](#the-five-files-in-which-loud-music-stops) | no v2 file has needed it |
  | the one channel beside the power of FFmpeg's two sides | 3.02 dB at a moment, 0.75 dB in a band of the song | [the most that the format's mixture adds, and half a step of a level](#what-step-7-found) | 1.84 dB (libxaac), 0.49 dB (`ps_06`) |
  | the same, where a sound stops | what the late copy may still sound: in full for 1,024 frames, then 20 dB less with each packet | [seen in what other decoders play](#what-step-7-found) | |
  | a side of FFmpeg's stereo, or of the format's own decoder's, above its level in ALIKE | 3.02 dB | the most that the late copy adds | 0.36 dB (fdkaac, 24 kbit/s) |
  | our two sides beside the formulas, of the file and of EVEN | 6.0 × 10⁻⁸ | one rounding of 32 bits | 3.0 × 10⁻⁸ |
  | our second band beside FFmpeg's, where each of 34 levels is another | 0.75 dB in the mean of the song | half a step of a level | 0.57 dB |
  | packets at the beginning that are not compared in two channels | 2 | FFmpeg's sides rise from silence there | |

  The limit for a side of the format's stereo was half a step of a level in the band of a whole song before the first
  figures were seen. That was wrong: in a steady tone the late copy adds up on one side for the whole song.
- **18 drawn songs** of v2 agree with FFmpeg as the 54 of v1 do, at worst 23.1 dB below what may differ.
- **Songs measured before are measured again.** The peaks of a v2 file are others now, under the same hash. So the core
  gives [the number of its way](06_Audio_Core_Design.md#measuring-a-song): 2 since this step.
- **What it costs:** a minute of Apple's file 126 ms of one core instead of 86, a jump 2.1 ms in the mean and 4.6 at the
  longest instead of 1.4 and 3.0. That is less than a stereo file of v1.
- **The rest is what it was:** 202 files of AAC-LC and 60 of v1, in mono, stereo and six channels, and 2,256 damaged
  copies of them give main's samples to the bit, and the same words.
- **31 controls,** each caught. The first ones showed that the song for the jumps happened to have no levels at all, so
  its two sides were alike and proved nothing. It is another one now, and it says that its sides differ. A jump, a lost
  packet, a level beyond the last one and levels of another kind have tests of their own.

## The proof

| What | How |
| --- | --- |
| Samples | against FFmpeg: Apple's files that are here and the ones Fraunhofer's and libxaac's encoders make, each at several rates and strengths, and the random packets of step 4, which use what no encoder does. The limit comes [from arithmetic](#how-far-two-decoders-may-be-apart), before ours is measured |
| Mono | against either side of FFmpeg's two, after both were seen to be equal (audit, 8) |
| v2 in mono | band by band and moment by moment the mean power of FFmpeg's two sides, √((l² + r²) / 2), against ours. The format's stereo keeps that, and not the sum of the sides, which is 3 dB off for a band on one side (audit, 7). And sample by sample: the test program crosses out the mark of v2's part in a copy of the file, which changes two bits a packet and no length, and FFmpeg then has a v1 file in mono. Behind a sound that stops the late copy is no fault ([how](#what-step-7-found)) |
| Places (step 8) | both sides, sample by sample in each band and packet, against FFmpeg's of a copy that says nothing of the width and has one level in each of the lowest bands ([how](#what-step-8-found)); and how loud a side of FFmpeg's stereo is at most |
| A jump | to every kind of place, against the uninterrupted song: the same samples, noise included, where that is promised; elsewhere the same lower half and no gap. In MP4 and in ADTS |
| Joins | a song cut in two by each encoder joins without a gap; what lies before the song is found from the files' computed music, not believed |
| Damage | [by chance](06_Audio_Core_Design.md#damaged-files-made-by-chance) and by [the search that learns](06_Audio_Core_Design.md#the-search-that-learns), which gets the new files to begin with. A damaged upper half costs the upper half of its packet |
| Units | a file of each kind: units equal to the rate, half of it, with and without a note, with and without an edit list |
| Controls | each new check gets one, as everywhere. The judge must notice in the drawn songs a place in the noise's table that is off by one, the first band of every packet one level step higher, and a sample of delay. Where the track cuts an encoder's file is held against the original: Apple's to half a frame, with one frame more and one less as its controls. fdkaac's files that count in units of two begin 1.1 to 1.3 frames early by what they say themselves and may be up to 1.5 early, so there one frame is not noticed. That it hears one step in a single quiet band, 60 dB below a loud one, is shown with two tones in `tests/test_audio_module_build.py` |
| Loudness | the measured height is FFmpeg's within the 0.1 LU of the rest |

### How far two decoders may be apart

Computed before our decoder is measured. FFmpeg works in 32 bit floats: one rounding changes a number by at most 2⁻²⁴ of
it, in the mean by 3.4 × 10⁻⁸. The upper half goes through about sixty additions and multiplications behind each other:
the lower half's transform, the bands, the filter, the gain, the bands back. Their roundings add up like chance, so √60
of them, 2.7 × 10⁻⁷ of the loudest thing in the packet, 131 dB below it.

**Two figures that stood here were wrong.** That was seen on 27 Dec by arithmetic alone, and what follows was written
down before the judge compared a song. A first comparison by hand was known by then (2.4 × 10⁻⁷ in the mean, 6.3 × 10⁻⁶
at the furthest); nothing here is taken from it.

- **2⁻²³ in the mean for all of it,** as for AAC-LC and Vorbis. That is 1.2 × 10⁻⁷, less than half of what is computed
  in the lines above it.
- **60 dB below each band** as the only room beside 120 dB below the loudest one. A quiet lower band that is raised
  brings up more:

  | Step | Figure |
  | --- | --- |
  | the analysis makes of white noise, in every band | 8√2 = 11.3 times as much: twice the root of the sum of the squares of every second number of its window |
  | the most a band is raised by | 1.585 √(level ÷ (1 + the copy's power)), full scale being 32,768. Where the lower band is silent, 1.585 √level |
  | so the rounding, beside √level, for each 16 bit step of the loudest sample below | 1.585 × 11.3 × 2.7 × 10⁻⁷ = 4.8 × 10⁻⁶ |
  | it stays 60 dB below √level up to a loudest sample of | 209 of 32,768 |
  | at full scale it lies below √level by | 16 dB |

  No other fixed figure can take its place: where a part begins with a sudden sound no noise is added, so a band can lie
  far below its level, while the rounding keeps to the level.

**The limits.**

- **For all of an encoder's file:** 2⁻²¹ in the mean, the next power of two above 2.7 × 10⁻⁷ = 2⁻²¹·⁸. At the furthest
  2⁻¹⁹: of the 384,000 samples of four seconds in stereo the furthest lies 6.3 times the mean away in 999 of 1000 files,
  and that is 2⁻¹⁹·².
- **For each band by itself,** 64 of them and every packet, because a wrong level in a quiet band drowns in the first.
  What differs may be as large as the largest of these:
  - 60 dB below that band of FFmpeg's sound;
  - 120 dB below the loudest band of that packet;
  - for the random packets, 20 dB above **what the format itself makes of a rounding.** The test program makes each song
    eight times more, by the plain float64 formulas of the test and never by our decoder, and puts in two roundings:
    onto the lower half white noise of 2.7 × 10⁻⁷ of the loudest sample in the packet and its two neighbours, because
    the transforms reach that far; and onto each of the sums over 38 steps, from which the filter takes its weights, 1.2
    × 10⁻⁷ of it, for a sum that grows step by step is rounded √(38 ÷ 3) times as much as one number. The mean energy of
    what then differs from the song without them, over the eight, is the measure.
- **Why 20 dB:** chance alone. A band and a moment with one short loud part in them may hold a single complex number.
  Its energy lies more than x times above the mean of eight others with a chance of (1 + x ÷ 8)⁻⁸. The 54 songs have 81
  channels of 40 packets and at most 64 bands, 207,360 such places. That a right decoder passes at all of them in 999 of
  1000 cases takes 19.0 dB; at 20 it fails once in 5,300.
- **Where that room comes within 25 dB of the band,** the place proves nothing about its level. One level step is 1.5 dB
  and differs by 15 dB below the band; a noise index that is off by one differs by 3 dB above it. The place is held to
  its room all the same (until 28 Dec it was left out; all 54 songs agree with it, too). The judge counts these places
  and tells each song's share; more than 5 % of all places with sound in them is a failure, for then the songs prove too
  little.
- **Where nothing is, nothing may be:** a band more than 95 dB below the loudest one counts as empty. It is held to the
  same room and is in no share.
- **What came out** (28 Dec, 54 songs): FFmpeg is nowhere nearer than 19.5 dB to what may differ. 147,934
  places have sound in them, and 4,828 of them, 3.3 %, prove nothing. What must be refused is refused, by so many
  places and at most so far over the limit: the noise's table one place later 1,686 and 71 dB, the first
  band of every packet a level step higher 477 and 52 dB, one sample late in every song, at least 58 dB. Of 270 songs
  drawn once by hand all agree, the nearest 19 dB away.
- **What came out for the encoders' files** (28 Dec): sixteen of fdkaac's, six of libxaac's, Apple's and one of FFmpeg's
  writer: 3.7 × 10⁻⁸ in the mean and 1.2 × 10⁻⁶ at the furthest. **Five files are beyond a fixed limit,** in 18 places
  of all their bands and in eleven samples: [why](#the-five-files-in-which-loud-music-stops). The pieces must lie on the
  song's packets: laid from the song's first frame on, one of Apple's mono files seemed to miss by 0.8 dB what it keeps
  by 2.1.
- **An encoder's file is asked itself.** If one breaks a fixed limit, the test program computes what roundings make of
  that very file, and it may differ by 20 dB more than that, in a band and in a single sample. How, and what is asked of
  it: [below](#the-five-files-in-which-loud-music-stops). The published songs have only the fixed limits. In them one
  good reason is known: where a pure tone is copied upwards and its own tone is taken out, what is left is nearly
  nothing, and it is then brought up to its level with all of its rounding.

#### The five files in which loud music stops

In each file all places lie in one packet, 48 to 101 dB softer than loud music that stopped one or two packets before it
or begins in the next. "120 dB below the loudest band of that packet" does not know the neighbour, but FFmpeg's rounding
of the loud packet reaches into the quiet one, because each block of the lower half sounds on into the next packet, and
each filterbank looks back. In none of the five packets is a tone taken out or added; every level stands at the format's
lowest, -72 dB.

| File | Beyond the fixed limits | FFmpeg there lies below the mean of what roundings make of the file, by at least | Places that then prove nothing |
| --- | --- | --- | --- |
| `fdk_he_longer.m4a` | packet 359, by the judge's count from the song's beginning 356: 4 places by up to 5.3 dB | 5.5 dB | 0.15 % |
| `xaac_he_mono.aac` | packet 52: 7 by 14.1 | 6.3 | 0.15 % |
| `xaac_he_64.aac` | packet 55: 5 by 1.0 | 6.3 | 0.60 % |
| `xaac_he_48.aac` | packet 50: 1 by 1.7, and eleven samples in packet 49, the furthest 4.07 × 10⁻⁶ | 15.7, and in the samples 4.9 | 0.71 % |
| `xaac_he_32.aac` | packet 37: 1 by 0.4 | 5.8 | 0.05 % |

- **It is not ours.** The same packets, computed by the plain formulas of the test in float64 from the same lower half,
  give the core's sound in all five files, no further off than 2.98 × 10⁻⁸: the one rounding to 32 bits at the end.
  FFmpeg's lies up to 4.07 × 10⁻⁶ from both.
- **The single sample is a filter of the lower half** (TNS): one of order 6 that raises its lines by 16 dB. The same
  filter with weights and sums of 32 bits, over our own numbers, makes the same burst of twenty samples: likeness 0.996,
  height 1.00, at the same frame. The weights alone make it 4.18 × 10⁻⁶.
- **How a file is asked** (`tests/rounded.cpp`, `--rounded`). The core's readers read it, everything behind them are the
  plain formulas. Eight times over, a rounding is put in where it arises, 2.7 × 10⁻⁷ each time: of every line that is
  read; of the lines a filter looks back on, and of its weights; of a block's mean, onto its lines, so that it lies
  under the block's own window; and of the mean over the 320 samples that a step of the filterbank sees. The sums over
  38 steps are rounded as for the drawn songs. What then differs from the exact sound is this file's own rounding.
- **What it may excuse.** A band or a sample may be 20 dB above the mean of the eight, as in the drawn songs, and no
  more. The mean over the file has no such room. The core itself must be the formulas' sound but for one rounding of 32
  bits, or the file is refused. More than 5 % of places that prove nothing refuse it, too. And in the very packet that
  needed it, one level step in the softest band that still proves something must be heard.
- **It fits.** Wherever this room counts, FFmpeg is at most 1.2 dB above the mean of the eight and half the time 10 dB
  below it. The drawn songs' simpler measure, by the loudest sample of three packets, would excuse the five files as
  well, but it is 25 to 78 dB too large there, and up to 7 % of the places would prove nothing. Three files in six
  channels, made here a second longer than the runner's, broke the fixed limits in 31 places and pass in the same way.
- **Only who breaks a limit is asked:** it takes a second for four seconds of sound.

**Its cost** was counted before it was measured: half a percent of one core in stereo, and less than two seconds to
measure a song of four minutes. [It is half of that](#what-steps-5-and-6-found).

**Linux at par:** nothing of it knows the system. Both systems build and test the same files with the same judge, as
now.

## What the app gains

- **Its own sounds:** a mail sound in HE-AAC plays instead of giving the default sound and a sentence. The module of the
  products is made of the same files, so nothing is added there. Steps 1 to 7
  come before the next release (lead, 27 Dec), so that no format is lost. A sound in v2 is heard in stereo, narrower
  than in the releases with FFmpeg.
- **Radio.** The directory that was asked ([Radio Browser](https://de1.api.radio-browser.info/json/codecs), 27 Dec)
  names the codec of every station:

  | Codec | Stations | Share |
  | --- | --- | --- |
  | MP3 | 48,910 | 69 % |
  | AAC (LC) | 11,004 | 15 % |
  | AAC+ (v1 and v2 together) | 9,589 | 13 % |
  | Ogg, FLAC | 516 | 1 % |
  | with video, or not known | 1,264 | 2 % |

  So the answer to the operator's question is yes, twice: only what plays is listed, by this field, and with v1 it is
  nearly all of it. What a station names is not always true, so the first packets still decide, and a station that turns
  out otherwise says why. How many of the 9,589 are v2 the directory does not say.
- **Podcasts** are MP3 or AAC-LC nearly always; a feed names the kind of file, but not v1 or v2.
