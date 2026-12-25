#pragma once

#include "../src/containers/flac_header.h"
#include "support.h"

namespace test {

// The two checksums of FLAC's frames: polynomials 7 and 8005 of 8 and 16 bits.
inline uint32_t flacSum(const uint8_t *data, size_t n, uint32_t poly, int bits)
{
    uint32_t sum = 0;
    for (size_t at = 0; at < n; ++at) {
        sum ^= uint32_t(data[at]) << (bits - 8);
        for (int i = 0; i < 8; ++i)
            sum = (sum << 1) ^ (sum >> (bits - 1) & 1 ? poly : 0);
        sum &= (1u << bits) - 1;
    }
    return sum;
}

// A FLAC file's beginning: 44.1 kHz, up to `longest` frames in a packet, and so many together, 0: it does not say.
inline Bytes flacHead(uint32_t channels, uint32_t bits, uint32_t longest, uint64_t frames)
{
    return Writer().text("fLaC").be(0x80, 1).be(34, 3).be(16, 2).be(longest, 2).be(0, 6)
        .be((uint64_t(44100) << 44) | (uint64_t(channels - 1) << 41) | (uint64_t(bits - 1) << 36) | frames, 8).be(0, 16).data;
}

// A file of packets that hold one number each, 0, for 4096 frames: 11 to 13 bytes, of which the last two are the checksum
// and the two before them that number.
inline Bytes stillFlac(uint32_t packets, uint64_t frames)
{
    Bytes file = flacHead(1, 16, 4096, frames);
    for (uint32_t number = 0; number < packets; ++number) {
        Bytes frame { 0xFF, 0xF8, 0xC9, 0x08 };
        if (number < 0x80)
            frame.push_back(uint8_t(number));
        else if (number < 0x800)
            frame.insert(frame.end(), { uint8_t(0xC0 | number >> 6), uint8_t(0x80 | (number & 63)) });
        else
            frame.insert(frame.end(), { uint8_t(0xE0 | number >> 12), uint8_t(0x80 | (number >> 6 & 63)), uint8_t(0x80 | (number & 63)) });
        frame.push_back(uint8_t(flacSum(frame.data(), frame.size(), 0x07, 8)));
        frame.insert(frame.end(), 3, 0);
        const uint32_t sum = flacSum(frame.data(), frame.size(), 0x8005, 16);
        frame.push_back(uint8_t(sum >> 8)), frame.push_back(uint8_t(sum));
        file.insert(file.end(), frame.begin(), frame.end());
    }
    return file;
}

// Makes both checksums right again, wherever something that can be a packet begins. Without that a damaged head is none, and
// what else is damaged is thrown away as soon as it has been unpacked.
inline void mendFlac(Bytes &file)
{
    using namespace srpss_audio;
    const FlacInfo info { 16, 65535, 44100, 2, 16, 0 }; // for what a head leaves to the description
    std::vector<std::pair<size_t, size_t>> heads; // where they begin, and where what they head begins
    for (size_t at = 0; at + kFlacHeaderBytes <= file.size(); ++at) {
        if (file[at] != 0xFF || (file[at + 1] & 0xFE) != 0xF8)
            continue;
        for (size_t n = 6; n <= kFlacHeaderBytes; ++n) { // its length shows when a right checksum stands at its end
            uint8_t &sum = file[at + n - 1];
            const uint8_t before = std::exchange(sum, uint8_t(flacSum(&file[at], n - 1, 0x07, 8)));
            if (FlacFrame frame; readFlacFrame(&file[at], kFlacHeaderBytes, info, frame) && frame.bytes == n) {
                heads.push_back({ at, at + n });
                break;
            }
            sum = before;
        }
    }
    for (size_t i = 0; i < heads.size(); ++i) {
        const size_t end = i + 1 < heads.size() ? heads[i + 1].first : file.size();
        if (end < heads[i].second + 2)
            continue;
        const uint32_t sum = flacSum(&file[heads[i].first], end - 2 - heads[i].first, 0x8005, 16);
        file[end - 2] = uint8_t(sum >> 8), file[end - 1] = uint8_t(sum);
    }
}

} // namespace test
