#pragma once

#include <cstdint>
#include <vector>

#include "../base/format.h"

namespace srpss_audio {

// Which speakers the channels are for, or the usual ones where the format's own do not fit their number. 0: nobody knows.
uint32_t arrangement(const Format &format);

// From a track's arrangement of speakers to the output's. A speaker both have keeps its sound. What the output has no
// speaker for goes to the ones beside it, with the weights of ITU-R BS.775 (a half of the power each); the bass channel,
// whose bass the others have too, is left out. If the sum could be louder than full scale, all of it is made quieter
// alike, so nothing is ever cut off. A speaker the track knows nothing of stays silent: nothing is made up.
class SpeakerMap {
public:
    // `there`: which of the output's speakers really exist. The channels of the others stay silent.
    SpeakerMap(const Format &from, const Format &to, uint32_t there = ~0u);

    bool nothing() const { return nothing_; } // the two are the same
    bool moves() const { return moves_; }     // every number stays what it is, at most in another place, and none is lost
    double quieter() const { return quieter_; } // what every number is divided by, so that no sum is cut off
    bool own() const { return own_; }         // the track has sound for more than the front pair
    bool toPair() const { return toPair_; }   // it all goes to the front pair, as if there were no other speakers
    void apply(const double *from, double *to, int64_t frames) const;
    bool operator==(const SpeakerMap &) const = default;

private:
    double &weight(uint32_t to, uint32_t from) { return weights_[size_t(to) * from_ + from]; }
    void place(uint32_t channel, uint32_t speaker, uint32_t theirs, uint32_t all, uint32_t ours);

    uint32_t from_, to_;
    std::vector<double> weights_;
    bool nothing_ = false, moves_ = true, own_ = false, toPair_ = false;
    double quieter_ = 1.0;
};

} // namespace srpss_audio
