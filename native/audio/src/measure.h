#pragma once

#include <atomic>
#include <optional>
#include <vector>

#include "base/digest.h"
#include "sound/beats.h"
#include "sound/meter.h"
#include "track.h"

namespace srpss_audio {

// The way in which songs are measured. It rises with every change of what a decoder makes of a file, or of what is
// measured in it: numbers that were kept with an older one are no longer true, and their song is measured again.
// 1: HE-AAC v2 played as one channel. 2: it has two sides. 3: MP3's checksums are read. 4: the leading
// voice's line. 5: that is right more often, and as sure of a whole phrase. 6: the beats. 7: the line is decided once they
// are known, and is steadier. 8: a sustained phase slip can share the main beat period. 9: the beats go on behind an edit
// that breaks the clock, and the pulse is silent where the song does not bear it out.
constexpr int kMeasuredBy = 9;

// What one pass over a song has found out about its sound: all that the library and the player want to know of it, so that
// no file is unpacked twice.
struct Measurement {
    std::optional<double> loudness; // LUFS. Nothing: no part of the song is loud enough to have one
    LoudnessCounts counts {};       // for its album's
    double peak = 0.0;              // the highest value, between its samples too. Full scale is 1
    double mixture = 0.0;           // the same on two speakers, with every channel at its full weight
    // The lowest and the highest value of every place, in 127ths of `peak`.
    std::vector<int8_t> waveform;
    std::vector<uint8_t> line;      // how loud it is and how high it goes in every half second (Meter::line)
    std::vector<uint8_t> voice;     // where its leading voice lies (VoiceLine)
    BeatMap beats;                  // none of an hour and more
    Digest::Value packets {};       // of all packets in the file. A tag or another name changes nothing of it
    int64_t frames = 0;             // as the player counts them: at the rate the song begins with
    CodecId codec = CodecId::Pcm;
    bool narrow = false;            // how wide its sounds are is not played. That is no trouble
    Format format;                  // rate 0: the file could not be opened, and `trouble` says why
    std::vector<Gap> gaps;
    Reason trouble;                 // why it is not all of the song
};

// Goes through the song in `reader` once, from its beginning to its end and as it is played: all its parts, without what an
// encoder put around them, and with silence where the file is damaged. It works on the thread that calls it, and only
// there. Nothing: `stop` was set. That ends it between two packets, inside very long ones, and in any search and any
// reading (Stoppable).
std::optional<Measurement> measure(Reader &reader, size_t places, const std::atomic<bool> &stop);

} // namespace srpss_audio
