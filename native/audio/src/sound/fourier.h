#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace srpss_audio {

// From time to frequency, for whatever looks at a sound in blocks that overlap by half.
class Fourier {
public:
    // Half of a block of about 43 ms: a power of two, the same length of time at every rate as nearly as that allows.
    static int64_t hopOf(uint32_t rate);

    explicit Fourier(size_t size); // of a block, a power of two

    // Complex numbers, unscaled. `room` is as long as the values, and either may come back as the other one's memory. Going
    // back is going forth with both parts of every number changed over.
    void transform(std::vector<double> &values, std::vector<double> &room) const;

    const size_t size;
    const std::vector<double> window; // the half of a sine: both halves of its square add up to one

private:
    const std::vector<double> turns_;
};

} // namespace srpss_audio
