#pragma once

#include <cstddef>
#include <cstdint>
#include <type_traits>
#include <vector>

namespace srpss_audio {

// How a file's version computes. The arithmetic wraps where the encoder's did, which is part of the format.
struct ApeRules {
    bool early = false; // before 3.98: the filters' weights move by steps of one size
    bool wide = false;  // 24 bit sound of the years 2019 to 2022: sums keep the bits that otherwise wrap away
};

// One of the long filters: it foretells a number from up to 1280 before it and learns from every error. T is int32_t, or
// int64_t for 32 bit sound. This is where nearly all the time goes.
template <typename T>
class ApeFilter {
public:
    ApeFilter(uint32_t taps, uint32_t shift); // taps: a multiple of 16
    void start();                             // forgets everything
    void run(T *sound, size_t count, ApeRules rules); // turns the errors into what they were made from, in place

private:
    using Small = std::conditional_t<std::is_same_v<T, int32_t>, int16_t, int32_t>;

    size_t taps_;
    uint32_t shift_;
    T mean_ = 0; // of the sizes of its results
    size_t at_;
    std::vector<Small> weights_;
    std::vector<Small> past_, steps_; // the last results, and by how much each moves its weight. What counts lies before at_
};

extern template class ApeFilter<int32_t>;
extern template class ApeFilter<int64_t>;

} // namespace srpss_audio