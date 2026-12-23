#pragma once

#include <cstdint>
#include <vector>

#include "filters.h"

namespace srpss_audio {

// What lies below a frequency, taken out of one channel. It falls as a Linkwitz-Riley crossover of the fourth order does, by
// 6 dB at the frequency and 24 dB an octave above it, but nothing comes later than anything else: it hears as far ahead as
// back. So what is left when it is taken away is the other half of the crossover, and both add up to the sound itself. It is
// computed at a rate that is just high enough for it. It never changes; what it remembers lies in a Trail.
class Lows {
public:
    Lows(double frequency, uint32_t rate);

    int64_t ahead() const { return (kPieces + reach_) * down_; }
    int64_t memory() const { return 2 * ahead(); } // frames that go in until what was before them no longer matters

    struct Trail {
        Past sound, slow, lows;
        int64_t silent = 0; // the last so many frames were nothing
    };
    void begin(Trail &trail, size_t most) const; // `most` frames at once
    // `count` frames go in, `place` is the first one's. Those that lie ahead() before them come out, and their lows.
    void pass(Trail &trail, const double *in, double *out, double *lows, int64_t count, int64_t place) const;

private:
    static constexpr int64_t kPieces = 12; // of the slow rate, that a filter between the two rates is long

    int64_t down_ = 1;  // so many frames are one at the slow rate
    int64_t reach_ = 1; // frames of that rate to either side that the slow filter hears
    std::vector<double> gather_, fall_, spread_; // to the slow rate, at it, and back, a row for every frame between two
};

} // namespace srpss_audio
