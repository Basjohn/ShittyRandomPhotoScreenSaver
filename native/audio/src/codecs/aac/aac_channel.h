#pragma once

#include <vector>

#include "../../base/bits.h"
#include "aac_tables.h"
#include "filterbank.h"

namespace srpss_audio {

constexpr uint32_t kAacMostBands = 51;

// The bands of a file's sampling rate, for long blocks and for short ones. Band b goes from edges[b] up to edges[b + 1].
struct AacBands {
    uint16_t edges[2][kAacMostBands + 1] = {};
    uint32_t count[2] = {};
    uint8_t shaped[2] = {}; // how many of them TNS may shape

    explicit AacBands(uint32_t rate);
};

// How a channel's packet is divided into blocks, and short blocks into groups that share their scale factors.
struct AacWindows {
    AacBlocks blocks = AacBlocks::Long;
    bool kbd = false;
    uint32_t bands = 0; // that have something in them, from the lowest on
    uint32_t groups = 1;
    uint8_t length[8] = { 1 }; // of each group, in blocks

    bool isShort() const { return blocks == AacBlocks::Short; }
    bool read(Bits &in, const AacBands &all); // false: damaged
};

// One channel of one packet, from its bits to its spectrum (ISO/IEC 14496-3, 4.4.2.7 and 4.6). Short blocks lie one behind
// the other, 128 numbers each.
class AacChannel {
public:
    struct Filter { // of TNS, over some of a block's lines
        uint16_t from, size;
        uint8_t order;
        bool down;
        double weights[12];
    };

    enum Book : uint8_t { Empty = 0, Escape = 11, Reserved = 12, Noise = 13, Against = 14, With = 15 };

    // `shared`: the windows a pair has in common. False: damaged.
    bool read(Bits &in, const AacBands &all, const AacWindows *shared);
    // Bands that are only told to be noise of some loudness. The same seed gives the same noise.
    void addNoise(const AacBands &all, uint64_t seed);
    // Calls visit(group, band, first, last) for every band of every block; first and last are places in the spectrum.
    template <typename Visit>
    void eachBand(const AacBands &all, Visit visit) const
    {
        const uint16_t *edges = all.edges[windows.isShort()];
        for (uint32_t group = 0, first = 0; group < windows.groups; first += windows.length[group++])
            for (uint32_t band = 0; band < windows.bands; ++band)
                for (uint32_t block = first; block < first + windows.length[group]; ++block)
                    visit(group, band, block * kAacShortFrames + edges[band], block * kAacShortFrames + edges[band + 1]);
    }
    // TNS, the last step before the filterbank: the spectrum was packed as the errors of a predictor that ran along it.
    void shape();

    AacWindows windows;
    uint8_t books[8][kAacMostBands] = {};
    int16_t factors[8][kAacMostBands] = {}; // a scale factor, the loudness of noise, or a place between two speakers
    double spectrum[kAacFrames] = {};
    std::vector<Filter> filters; // for shape()

private:
    bool readBooks(Bits &in);
    bool readFactors(Bits &in, int32_t first);
    bool readFilters(Bits &in, const AacBands &all);
    bool readSpectrum(Bits &in, const AacBands &all);

    struct {
        uint16_t at;
        uint8_t height;
    } pulses_[4] = {};
    uint32_t pulseCount_ = 0;
};

} // namespace srpss_audio
