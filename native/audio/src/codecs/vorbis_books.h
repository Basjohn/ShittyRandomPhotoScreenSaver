#pragma once

#include <algorithm>
#include <bit>
#include <cstddef>
#include <cstdint>

namespace srpss_audio {

// How many words the code books of a Vorbis stream have together, by its third header (from the header's name on). Twelve
// bytes can name eight million of them, and the library takes memory for all before anything shows that they are there. It
// is read as far as it can be read: what is wrong with it otherwise, the library will say.
inline uint64_t vorbisWords(const uint8_t *header, size_t n)
{
    uint64_t at = 7 * 8; // bits
    const auto isPast = [&] { return at > uint64_t(n) * 8; };
    const auto read = [&](uint32_t bits) { // the lowest first; behind the end there are zeros
        uint32_t value = 0;
        for (uint32_t i = 0; i < bits; ++i, ++at)
            value |= at / 8 < n ? uint32_t(header[at / 8] >> (at % 8) & 1) << i : 0u;
        return value;
    };
    uint64_t words = 0;
    for (uint32_t books = read(8) + 1; books > 0 && read(24) == 0x564342; --books) {
        const uint32_t dimensions = read(16), entries = read(24);
        words += entries;
        if (read(1)) { // it says how many words there are of each length
            at += 5;
            for (uint32_t named = 0; named < entries; named += read(uint32_t(std::bit_width(entries - named))))
                if (isPast())
                    return words;
        } else if (read(1)) { // it says of each word whether it is there
            for (uint32_t i = 0; i < entries && !isPast(); ++i)
                if (read(1))
                    at += 5;
        } else {
            at += uint64_t(entries) * 5;
        }
        const uint32_t kind = read(4); // of the values that belong to them
        if (kind == 0)
            continue;
        at += 64;
        const uint32_t bits = read(4) + 1;
        at += 1;
        uint64_t values = uint64_t(entries) * dimensions;
        if (kind == 1) { // as many as give a grid of so many dimensions
            const auto fits = [&](uint64_t side) {
                uint64_t all = 1;
                for (uint32_t i = 0; i < dimensions && all <= entries; ++i)
                    all *= side;
                return all <= entries;
            };
            values = dimensions == 1 ? entries : 0;
            while (dimensions > 1 && fits(values + 1))
                ++values;
        }
        at += values * bits;
        if (kind > 2 || isPast())
            break;
    }
    return words;
}

} // namespace srpss_audio
