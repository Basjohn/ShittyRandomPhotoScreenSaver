#pragma once

#include <vector>

#include "sbr_data.h"
#include "sbr_filterbank.h"

namespace srpss_audio {

// Brings one channel from its lower half to the bands of its whole sound. What it gives is six steps late.
class SbrUpper {
public:
    // The next packet of 1024 samples. `side`: what it says about this channel's upper half, null: there is none, and the lower
    // half is all. `since`, `tone`: how many steps there were under this header before this packet's first one, and which
    // quarter of a tone's turn that one has. `all`: gets the packet's steps, and comes
    // empty.
    void run(const double *low, const SbrReader &reader, const SbrSide *side, uint32_t since, uint32_t tone, Complex (*all)[kSbrBands]);
    void reset() { *this = {}; }

private:
    static constexpr uint32_t kEarly = 8; // steps of the lower half that are kept for the next packet
    static constexpr uint32_t kLate = 6;  // steps by which an upper half may end late, and by which all of the sound is late
    static constexpr uint32_t kMost = kSbrMostLevels, kSmooth = 4;

    struct Gains { // of one part, for each band: of the copy, of the noise and of the tones
        double copy[kMost], noise[kMost], tone[kMost];
        bool calm; // the gains change slowly, and there is noise
    };

    void flatten(const SbrBands &bands, const SbrSide &side);
    void keepTones(const SbrBands &bands, const SbrSide &side);
    void copyUp(const SbrBands &bands, const SbrSide &side, Complex (*high)[kSbrSteps + kLate]) const;
    void weigh(const SbrReader &reader, const SbrSide &side, uint32_t part, const Complex (*high)[kSbrSteps + kLate], Gains &gains) const;

    SbrAnalysis analysis_;
    Complex low_[kEarly + kSbrSteps][kSbrLowBands] = {}; // begins with the last steps of the packet before
    uint32_t from_ = kSbrLowBands;                       // where the last packet's upper half began
    Complex late_[kLate][kSbrBands] = {};                // what it had beyond its end
    uint32_t lateSteps_ = 0;
    double strength_[kSbrMostNoises] = {}; // of the filter that takes the lower half's tones out
    uint8_t flattened_[kSbrMostNoises] = {};
    bool tones_[kSbrBands] = {}; // that sounded at the packet's end
    bool hitLate_ = false;       // the next packet begins with a sudden sound
    bool going_ = false;         // there are gains of the last packet
    double copy_[kSmooth][kMost] = {}, noise_[kSmooth][kMost] = {}; // the gains of its last steps
};

// The upper half of one element of the packets, a channel or a pair. Its sound is late by kSbrDelay and six steps more.
class SbrElement {
public:
    SbrElement(uint32_t rate, uint32_t channels, bool halved) : reader_(rate, channels), uppers_(channels), halved_(halved) { }

    // First each packet is read, then each of its channels is run. `packet`: its number in the song. `in`: as SbrReader::read
    // has it, null: it has no upper half. The number of the first packet behind a jump says which header holds there.
    void read(int64_t packet, const Bits *in, uint64_t end, bool checked);
    void run(uint32_t channel, const double *low, double *sound); // 1024 samples become 2048, or 1024 if `halved`
    void runPlaced(const double *low, double *left, double *right); // of an only channel: both sides that it stands for
    void reset(); // the next packet comes from another place

    bool there() const { return there_; } // the packet had an upper half that made sense
    bool begun() const { return reader_.divided(); } // some header has come
    bool known(uint32_t channel) const { return there_ && reader_.side(channel).known; } // its levels need no packet before it
    bool spatial() const { return there_ && reader_.spatial(); }

private:
    // The noise's table begins again where a header divides the upper half anew, the tones go on turning through the whole song.
    // Where that was is kept, so that a jump finds both.
    struct Header {
        int64_t packet; // which one brought it
        SbrHeader header;
        uint32_t begin[2] = {}, tone[2] = {}; // of each channel: the first step of this packet under it, and the turn there
    };

    // Steps between a header's first one and this packet's. All that counts are the last bits, so it may wrap.
    static uint32_t since(const Header &header, int64_t packet, uint32_t channel)
    {
        return uint32_t(packet - header.packet) * kSbrSteps - header.begin[channel];
    }
    // The same for what a file says once about its two sides.
    struct PlacesHeader {
        int64_t packet;
        SbrPlacesHeader header;
    };

    // The first header behind this packet's.
    template <typename T>
    static typename std::vector<T>::iterator after(std::vector<T> &headers, int64_t packet);

    SbrReader reader_;
    std::vector<SbrUpper> uppers_;
    SbrPlacer placer_;
    SbrSynthesis syntheses_[2]; // of each side
    std::vector<Header> headers_; // each one that brought another division, in the packets' order
    std::vector<PlacesHeader> placesHeaders_; // each one that is not like the one before it
    bool halved_, jumped_ = true, there_ = false;
    uint32_t since_[2] = {}, tone_[2] = {}; // of each channel at this packet's first step: steps under this header, and the turn
};

} // namespace srpss_audio
