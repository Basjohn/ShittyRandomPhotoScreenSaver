#pragma once

#include <atomic>
#include <optional>
#include <vector>

#include "base/digest.h"
#include "sound/meter.h"
#include "track.h"

namespace srpss_audio {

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
    Digest::Value packets {};       // of all packets in the file. A tag or another name changes nothing of it
    int64_t frames = 0;             // as the player counts them: at the rate the song begins with
    CodecId codec = CodecId::Pcm;
    bool asOne = false;             // it has two sides, and both are played as one channel. That is no trouble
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
