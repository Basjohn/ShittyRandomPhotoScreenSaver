#pragma once

#include <cstdint>

namespace srpss_audio {

// The noise that is added before a number is rounded to the output's depth: the sum of two even chances, up to one step to
// either side. With it the error of rounding has nothing to do with the music any more, neither its mean nor its strength:
// no distortion, no breathing noise, and what is quieter than one step is still there. Each sample gets its own.
class Dither {
public:
    double next()
    {
        // splitmix64: two numbers of 32 bits from one step
        uint64_t mixed = (state_ += 0x9E3779B97F4A7C15ull);
        mixed = (mixed ^ (mixed >> 30)) * 0xBF58476D1CE4E5B9ull;
        mixed = (mixed ^ (mixed >> 27)) * 0x94D049BB133111EBull;
        mixed ^= mixed >> 31;
        return (double(mixed >> 32) - double(mixed & 0xFFFFFFFFull)) / 4294967296.0;
    }

private:
    uint64_t state_ = 0;
};

} // namespace srpss_audio
