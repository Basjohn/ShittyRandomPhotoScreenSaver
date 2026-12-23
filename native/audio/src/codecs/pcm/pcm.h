#pragma once

#include <cstdint>
#include <vector>

#include "../../base/format.h"

namespace srpss_audio {

enum class PcmKind : uint8_t { Signed, Unsigned, Float, ALaw, MuLaw };

// How a WAV or AIFF file lays out one unpacked sample; the pcm codec's setup.
struct PcmLayout {
    PcmKind kind = PcmKind::Signed;
    uint8_t bytes = 2;
    bool bigEndian = false;

    bool usable() const
    {
        switch (kind) {
        case PcmKind::Signed: return bytes >= 1 && bytes <= 4;
        case PcmKind::Float: return bytes == 4 || bytes == 8;
        default: return bytes == 1;
        }
    }
    SampleType type() const
    {
        if (kind == PcmKind::Float)
            return bytes == 8 ? SampleType::F64 : SampleType::F32;
        return kind == PcmKind::Signed && bytes > 2 ? SampleType::S32 : SampleType::S16;
    }
    std::vector<uint8_t> setup() const { return { uint8_t(kind), bytes, uint8_t(bigEndian) }; }
};

} // namespace srpss_audio
