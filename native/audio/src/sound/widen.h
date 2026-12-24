#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>

#include "../base/format.h"

namespace srpss_audio {

namespace widening {

constexpr double kMostLevel = 1e6; // full scale is 1. What is beyond this, or no number at all, is no sound

template <typename T>
void whole(const uint8_t *from, double *to, size_t count, double scale)
{
    const T *samples = reinterpret_cast<const T *>(from);
    for (size_t i = 0; i < count; ++i)
        to[i] = double(samples[i]) * scale;
}

// Floats can hold anything. One "not a number" would silence every filter behind it for good.
template <typename T>
void floating(const uint8_t *from, double *to, size_t count)
{
    const T *samples = reinterpret_cast<const T *>(from);
    for (size_t i = 0; i < count; ++i)
        to[i] = std::abs(double(samples[i])) <= kMostLevel ? double(samples[i]) : 0.0;
}

} // namespace widening

// A track's samples as the numbers everything behind it reckons with: full scale is 1.
inline void widen(SampleType type, const uint8_t *from, double *to, size_t count)
{
    switch (type) {
    case SampleType::S16: return widening::whole<int16_t>(from, to, count, 1.0 / 32768.0);
    case SampleType::S32: return widening::whole<int32_t>(from, to, count, 1.0 / 2147483648.0);
    case SampleType::F32: return widening::floating<float>(from, to, count);
    case SampleType::F64: return widening::floating<double>(from, to, count);
    }
}

} // namespace srpss_audio
