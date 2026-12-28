#pragma once

#include "../../base/bits.h"
#include "cosine.h"
#include "sbr_filterbank.h"

namespace srpss_audio {

constexpr uint32_t kSbrMostMoments = 4;

// What a packet of HE-AAC's second version says of where its one channel lies between two sides. Several times in a packet each
// band of the filterbank has a place: the share of its power that the left side gets. In between it moves evenly.
struct SbrPlaces {
    uint32_t moments = 0; // 0: all stays where it is
    uint8_t steps[kSbrMostMoments] = {}; // so many steps of the packet are over when a moment's places are reached
    double left[kSbrMostMoments][kSbrBands] = {};

    static SbrPlaces middle(); // both sides alike, at the packet's end
};

// What the file says once for many packets: what each of them tells.
struct SbrPlacesHeader {
    uint8_t levels = 0;     // how many bands have a level, 0: there are none, and all is in the middle
    bool fine = false;      // levels in the finer steps
    uint8_t likenesses = 0; // how many have a measure of how alike the two sides are. That is not used
    bool more = false;      // something follows that is not used either

    bool operator==(const SbrPlacesHeader &) const = default;
};

// Reads that part of each packet.
class SbrPlacesReader {
public:
    // `in` stands where the part begins, behind the number that says what it is, and `end` is where it must have ended. What makes
    // no sense (false), or leans on something that was lost, puts all in the middle.
    bool read(Bits in, uint64_t end, SbrPlaces &places);
    void begin(const SbrPlacesHeader *header, bool first); // as SbrReader::begin()
    void miss() { known_ = false; } // a packet was lost: a difference to its levels has nothing to stand on

    const SbrPlacesHeader *header() const { return told_ ? &header_ : nullptr; } // null: none came yet

private:
    bool take(Bits &in, uint64_t end, SbrPlaces &places);

    SbrPlacesHeader header_;
    bool told_ = false, known_ = true;
    // The levels that a difference in time is told to. They outlive a header with more or fewer bands or finer steps: ten levels are two of
    // twenty each, and a band that was not told before lies in the middle.
    int8_t before_[34] = {};
};

// Makes the two sides. Together they always have the power of the one channel.
class SbrPlacer {
public:
    // The next packet: `left` holds the channel's bands and becomes the left side.
    void run(const SbrPlaces &places, Complex (*left)[kSbrBands], Complex (*right)[kSbrBands]);
    void reset() { *this = {}; }

private:
    bool begun_ = false; // the first places hold from the packet's beginning on
    double left_[kSbrBands] = {};
};

} // namespace srpss_audio
