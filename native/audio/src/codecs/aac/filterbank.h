#pragma once

#include <array>
#include <cstdint>

namespace srpss_audio {

constexpr uint32_t kAacFrames = 1024;    // of a packet
constexpr uint32_t kAacShortFrames = 128; // of one of the eight short blocks it may have instead

// How a packet's blocks overlap with their neighbours, numbered as in the bitstream.
enum class AacBlocks : uint8_t { Long, Start, Short, Stop };

// Turns one channel's spectra back into sound. Every block overlaps the one before it by half: only the two together are
// right.
class AacFilterbank {
public:
    // `spectrum`: 1024 numbers, or eight times 128 for short blocks; they are used up. `kbd`: the shape of this packet's
    // slopes. `sound` gets the next 1024 samples, 1 being full scale.
    void run(double *spectrum, AacBlocks blocks, bool kbd, double *sound);
    void reset() { *this = {}; }

private:
    std::array<double, kAacFrames> tail_ {}; // of the last packet, already under its slope
    bool kbd_ = false;                       // the shape of the last packet's slopes
};

} // namespace srpss_audio
