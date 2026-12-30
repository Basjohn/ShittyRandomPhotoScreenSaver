#pragma once

#include <array>
#include <atomic>
#include <cstdint>
#include <vector>

#include "beats.h"
#include "onsets.h"

namespace srpss_audio {

// Which places of a song lie alike: a verse goes on over the bars of the one before it, and what both have is no voice. The
// beats say where to look and the moments at which it gets louder say what is alike. What sounds there is never compared.
class Alike {
public:
    static constexpr size_t kMost = 15;
    Alike(const Onsets &onsets, const BeatMap &map, const std::atomic<bool> &stop);

    // The seconds that lie as far behind their beat as this one does behind its own, the most alike first, and how many.
    // None before the first beat and behind the last, and none in a song that has too few.
    size_t of(double second, std::array<double, kMost> &where) const;

private:
    std::vector<double> beats_;
    std::vector<std::array<uint32_t, kMost>> others_; // of each beat the beats like it
};

} // namespace srpss_audio
