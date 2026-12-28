#pragma once

#include "../../base/bits.h"
#include "sbr_bands.h"
#include "sbr_places.h"

namespace srpss_audio {

constexpr uint32_t kSbrMostParts = 5;

// What a packet says about the upper half of one channel. Its time counts in slots, two steps of the filterbank each, and a
// packet has 16 of them. It may begin and end up to three slots late, and then the next one begins where it ended.
struct SbrSide {
    uint32_t parts = 0; // each with levels of its own
    bool whole = false; // the packet is one part, told as such
    uint8_t edges[kSbrMostParts + 1] = {};
    bool fine[kSbrMostParts] = {};
    int hit = -1; // the part that begins with a sudden sound, `parts` being the next packet's first, -1: none
    uint32_t noiseParts = 0;
    uint8_t noiseEdges[3] = {};
    uint8_t flatten[kSbrMostNoises] = {}; // how far the lower half's own tones are taken out of the copy, by bands of noise
    bool tones[kSbrMostLevels] = {};      // whether a fine level has a pure tone in it
    // False: the levels are told as differences to some that were lost. The rest still counts.
    bool known = false;
    double levels[kSbrMostParts][kSbrMostLevels] = {}; // the power of the sound, full scale being 32768
    double noise[2][kSbrMostNoises] = {};              // the power of the noise beside that of the sound
};

// Reads the upper half's part of one element of each packet: of one channel, or of a pair.
class SbrReader {
public:
    SbrReader(uint32_t rate, uint32_t channels) : rate_(rate), channels_(channels) { } // the rate of the finished sound

    // `in` stands where the upper half begins, behind the four bits that say so, and `end` is where its element ends.
    // `checked`: it begins with a checksum. False: it makes no sense, or no header came yet, and nothing was taken from it.
    bool read(Bits in, uint64_t end, bool checked);
    // The packets before the next one are not there, and these are the last headers that came with one of them. Null: none.
    // `first`: it is the song's first one, and nothing is missing.
    void begin(const SbrHeader *header, const SbrPlacesHeader *places, bool first);
    void miss(); // one packet told nothing: a difference to its levels has nothing to stand on

    const SbrBands &bands() const { return now_.bands; }
    const SbrHeader &header() const { return now_.header; }
    bool divided() const { return now_.divided; }     // whether there was a header
    bool anew() const { return now_.anew; }           // this packet brought another division of the upper half
    bool spatial() const { return now_.spatial; }     // this packet can make two channels of one: HE-AAC v2
    const SbrPlaces &places() const { return places_; } // and where between them its sound lies
    const SbrPlacesHeader *placesHeader() const { return now_.sides.header(); }
    const SbrSide &side(uint32_t channel) const { return sides_[channel]; }

private:
    // The levels a difference is told to.
    struct Before {
        bool known = false, noiseKnown = false;
        int16_t levels[kSbrMostLevels] = {}, noise[kSbrMostNoises] = {};
    };
    struct State {
        SbrHeader header;
        SbrBands bands;
        bool divided = false, anew = false, spatial = false;
        Before before[2];
        SbrPlacesReader sides;
    };
    struct Told { // levels as they stand in the file
        bool coarse = false;
        bool inTime[kSbrMostParts] = {}, noiseInTime[2] = {};
        int16_t levels[kSbrMostParts][kSbrMostLevels] = {}, noise[2][kSbrMostNoises] = {};
    };

    static bool readHeader(Bits &in, State &state, uint32_t rate);
    static bool readTimes(Bits &in, SbrSide &side);
    static void readWays(Bits &in, const SbrSide &side, Told &told);
    static bool readLevels(Bits &in, const State &state, bool balance, SbrSide &side, Before &before, Told &told);
    static bool readNoise(Bits &in, const State &state, bool balance, SbrSide &side, Before &before, Told &told);
    static void weigh(const State &state, const Told &told, SbrSide &side);
    static void weighPair(const State &state, const Told *told, SbrSide *sides);

    uint32_t rate_, channels_;
    State now_;
    SbrSide sides_[2];
    SbrPlaces places_;
};

} // namespace srpss_audio
