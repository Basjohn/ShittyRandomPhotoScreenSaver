#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "../base/bytes.h"
#include "../base/format.h"

namespace srpss_audio {

constexpr size_t kFlacInfoBytes = 34;   // STREAMINFO, the one block every FLAC stream has
constexpr size_t kFlacHeaderBytes = 16; // the longest frame header

struct FlacInfo {
    uint32_t minBlock = 0, maxBlock = 0, rate = 0, channels = 0, bits = 0;
    int64_t frames = 0; // 0: not known

    bool usable() const { return rate > 0 && bits >= 4; }
};

inline FlacInfo readFlacInfo(const uint8_t *p)
{
    const uint64_t packed = be64(p + 10);
    return { be16(p), be16(p + 2), uint32_t(packed >> 44), uint32_t((packed >> 41) & 7) + 1,
             uint32_t((packed >> 36) & 31) + 1, int64_t(packed & 0xFFFFFFFFFull) };
}

inline Format flacFormat(const FlacInfo &info)
{
    return { info.rate, info.channels, usualLayout(info.channels), info.bits > 16 ? SampleType::S32 : SampleType::S16,
             info.bits, false };
}

struct FlacFrame {
    uint32_t bytes = 0; // of the header
    uint32_t samples = 0, rate = 0, channels = 0, bits = 0;
    bool variable = false; // `number` counts samples, not frames
    uint64_t number = 0;

    // The most bytes all of it can have: packing makes no sound larger than this.
    size_t most() const { return size_t(samples) * channels * ((bits + 7) / 8 + 1) + 1024; }
};

// A description for sound that has none.
inline std::vector<uint8_t> describeFlac(const FlacFrame &frame)
{
    std::vector<uint8_t> info(kFlacInfoBytes);
    const uint64_t packed
        = (uint64_t(frame.rate) << 44) | (uint64_t(frame.channels - 1) << 41) | (uint64_t(frame.bits - 1) << 36);
    info[0] = info[2] = uint8_t(frame.samples >> 8);
    info[1] = info[3] = uint8_t(frame.samples);
    for (size_t i = 0; i < 8; ++i)
        info[10 + i] = uint8_t(packed >> (56 - 8 * i));
    return info;
}

// Whether a whole frame header stands at p: its checksum is right. Every frame says itself what it is, and that counts;
// `info` only fills in what it leaves to the stream's description.
inline bool readFlacFrame(const uint8_t *p, size_t n, const FlacInfo &info, FlacFrame &frame)
{
    if (n < 6 || p[0] != 0xFF || (p[1] & 0xFE) != 0xF8 || (p[3] & 1))
        return false;
    const uint32_t blockCode = p[2] >> 4, rateCode = p[2] & 15, channelCode = p[3] >> 4, bitsCode = (p[3] >> 1) & 7;
    static constexpr uint8_t kBits[] = { 0, 8, 12, 0, 16, 20, 24, 32 };
    if (blockCode == 0 || rateCode == 15 || channelCode > 10 || bitsCode == 3)
        return false;
    const uint32_t channels = channelCode < 8 ? channelCode + 1 : 2, bits = bitsCode ? kBits[bitsCode] : info.bits;
    // The frame's number, written like a UTF-8 character of up to seven bytes.
    size_t at = 4;
    int more = 0;
    uint64_t number = p[at++];
    if (number & 0x80) {
        while (more < 7 && (number & (0x40u >> more)))
            ++more;
        if (more == 0 || more > 6)
            return false;
        number &= 0x3Fu >> more;
    }
    if (n < at + size_t(more) + 5)
        return false;
    for (; more; --more, ++at) {
        if ((p[at] & 0xC0) != 0x80)
            return false;
        number = (number << 6) | (p[at] & 0x3F);
    }
    uint32_t samples = 0;
    if (blockCode == 1)
        samples = 192;
    else if (blockCode < 6)
        samples = 576u << (blockCode - 2);
    else if (blockCode == 6)
        samples = uint32_t(p[at++]) + 1;
    else if (blockCode == 7)
        samples = uint32_t(be16(p + at)) + 1, at += 2;
    else
        samples = 256u << (blockCode - 8);
    static constexpr uint32_t kRates[]
        = { 0, 88200, 176400, 192000, 8000, 16000, 22050, 24000, 32000, 44100, 48000, 96000 };
    uint32_t rate = rateCode == 0 ? info.rate : rateCode < 12 ? kRates[rateCode] : 0;
    if (rateCode == 12)
        rate = uint32_t(p[at++]) * 1000;
    else if (rateCode > 12)
        rate = uint32_t(be16(p + at)) * (rateCode == 14 ? 10 : 1), at += 2;
    if (rate == 0 || bits < 4 || crc8(0, p, at) != p[at])
        return false;
    frame = { uint32_t(at + 1), samples, rate, channels, bits, (p[1] & 1) != 0, number };
    return true;
}

} // namespace srpss_audio
