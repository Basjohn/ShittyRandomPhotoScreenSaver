#pragma once

#include <cstdint>

namespace srpss_audio {

constexpr uint32_t kSbrMostLevels = 48; // bands with a level of their own
constexpr uint32_t kSbrMostNoises = 5;  // bands with a loudness of noise of their own
constexpr uint32_t kSbrMostCopies = 5;

// What a file says once for many packets, numbered as in the bitstream.
struct SbrHeader {
    bool coarse = false;                    // levels in steps of 3 dB instead of 1.5 dB
    uint8_t start = 0, stop = 0;            // where the upper half begins and ends
    uint8_t skipped = 0;                    // bands at its beginning that are left to the lower half
    uint8_t scale = 2, wide = 1, noise = 2; // how many bands there are, above the first octave, and with noise
    uint8_t limits = 2, limit = 2;          // how many bands share a limit of their gains, and how high it is
    bool each = true;                       // levels are compared with each band of the filterbank and not with all of a level's
    bool sharp = true;                      // gains change at once

    // Whether both divide the upper half in the same way.
    bool likewise(const SbrHeader &other) const
    {
        return start == other.start && stop == other.stop && skipped == other.skipped && scale == other.scale && wide == other.wide
            && noise == other.noise;
    }
};

// How a header divides the upper half (ISO/IEC 14496-3, 4.6.18.3 and 4.6.18.6). All places are bands of the filterbank.
struct SbrBands {
    uint32_t from = 0, to = 0;                // the whole upper half
    uint32_t levels[2] = {};                  // how many levels there are, told coarsely and finely
    uint8_t edges[2][kSbrMostLevels + 1] = {}; // level i goes from edges[fine][i] up to edges[fine][i + 1]
    uint32_t noises = 0;
    uint8_t noiseEdges[kSbrMostNoises + 1] = {};
    uint32_t limits = 0; // bands that share a limit
    uint8_t limitEdges[kSbrMostLevels / 2 + kSbrMostCopies + 1] = {};
    uint32_t copies = 0; // what the upper half is copied from: pieces of the lower half, one behind the other
    struct {
        uint8_t from, size;
    } copied[kSbrMostCopies] = {};

    // `rate`: of the finished sound. False: no such upper half can be.
    bool divide(const SbrHeader &header, uint32_t rate);

private:
    void limitTo(uint32_t perOctave);
    bool copyFrom(const uint8_t *all, uint32_t count, uint32_t start, uint32_t rate);
};

} // namespace srpss_audio
