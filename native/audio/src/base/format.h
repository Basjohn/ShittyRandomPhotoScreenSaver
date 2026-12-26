#pragma once

#include <cstdint>

namespace srpss_audio {

// How one sample is stored. Integers are held left-justified: full scale is always the type's full scale, so every depth
// means the same to the mixer and shifts back exactly.
enum class SampleType : uint8_t { S16, S32, F32, F64 };

// Floats may go beyond full scale, which is 1. What lies further from 0 than this, or is no number at all, is no sound.
constexpr double kMostSound = 256;

constexpr uint32_t sampleBytes(SampleType type)
{
    return type == SampleType::S16 ? 2u : type == SampleType::F64 ? 8u : 4u;
}

// The speaker bits of Windows' channel mask. Channels always lie in the order of their bits.
enum Speaker : uint32_t {
    FrontLeft = 0x1, FrontRight = 0x2, FrontCenter = 0x4, LowFrequency = 0x8, BackLeft = 0x10, BackRight = 0x20,
    FrontLeftOfCenter = 0x40, FrontRightOfCenter = 0x80, BackCenter = 0x100, SideLeft = 0x200, SideRight = 0x400
};

constexpr uint32_t kLeastRate = 1000;
constexpr uint32_t kMostRate = 768000;
constexpr uint32_t kMostChannels = 32;
// More frames than any song has: months. A file that claims more has this many, and whoever asks for one behind it is taken
// there, so that places can still be added up, and counted at any other rate.
constexpr int64_t kFarthest = int64_t(1) << 42;

// The layout a channel count usually means where a file names none. 0: no layout.
constexpr uint32_t usualLayout(uint32_t channels)
{
    constexpr uint32_t layouts[] = { 0, 0x4, 0x3, 0x7, 0x33, 0x37, 0x3F, 0x70F, 0x63F };
    return channels < 9 ? layouts[channels] : 0;
}

// The one description of sound: files, engine and outputs use the same record.
struct Format {
    uint32_t rate = 0;
    uint32_t channels = 0;
    uint32_t layout = 0; // speaker bits, 0: no layout
    SampleType type = SampleType::S16;
    uint32_t bits = 0;   // the bits that count
    bool untouchable = false; // digital passthrough: no stage may change it

    uint32_t frameBytes() const { return channels * sampleBytes(type); }
    bool usable() const { return rate >= kLeastRate && rate <= kMostRate && channels > 0 && channels <= kMostChannels; }
    bool operator==(const Format &) const = default;
};

} // namespace srpss_audio
