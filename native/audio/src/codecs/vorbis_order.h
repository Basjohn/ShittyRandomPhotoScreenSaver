#pragma once

#include <cstdint>

namespace srpss_audio {

// Vorbis and Opus put their channels in an order of their own. For each of ours, the one of theirs; more than eight
// channels have no order and stay as they are.
inline uint32_t vorbisChannel(uint32_t channels, uint32_t ours)
{
    static constexpr uint8_t kOrder[9][8] = {
        {}, { 0 }, { 0, 1 }, { 0, 2, 1 }, { 0, 1, 2, 3 }, { 0, 2, 1, 3, 4 }, { 0, 2, 1, 5, 3, 4 }, { 0, 2, 1, 6, 5, 3, 4 },
        { 0, 2, 1, 7, 5, 6, 3, 4 }
    };
    return channels < 9 ? kOrder[channels][ours] : ours;
}

} // namespace srpss_audio
