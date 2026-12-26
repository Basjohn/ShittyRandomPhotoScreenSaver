#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

namespace test {

// One input of the search that learns (main.cpp): a few bytes that say what is done with a file, and behind them the file.
// The search changes both.
struct Input {
    static constexpr size_t kHead = 11;

    std::array<int64_t, 4> places {}; // where the four jumps go
    uint32_t reads = 0;               // while the song is measured, nobody wants it any more from this reading of the file on. 0: from none
    uint32_t patience = 0;            // nor after so many milliseconds
    std::vector<uint8_t> file;

    Input() = default;
    Input(const uint8_t *data, size_t size) : file(data + kHead, data + size)
    {
        for (size_t i = 0; i < places.size(); ++i) {
            // Every frame of a short song, and beyond that the far ends of all numbers.
            const auto number = uint32_t(data[2 * i] | data[2 * i + 1] << 8);
            places[i] = number < 0xFF00 ? int64_t(number) : std::numeric_limits<int64_t>::max() >> (number & 0x3F);
        }
        reads = uint32_t(data[8] | data[9] << 8);
        patience = 1u << (data[10] % 12);
    }

    // Nobody gives up before a small file is measured from its beginning to its end, its later parts and its picture, too.
    static std::vector<uint8_t> packed(const std::vector<uint8_t> &file, const std::array<uint16_t, 4> &places, uint16_t reads)
    {
        std::vector<uint8_t> out;
        for (const uint16_t place : places)
            out.push_back(uint8_t(place)), out.push_back(uint8_t(place >> 8));
        out.push_back(uint8_t(reads)), out.push_back(uint8_t(reads >> 8));
        out.push_back(11);
        out.insert(out.end(), file.begin(), file.end());
        return out;
    }
};

} // namespace test
