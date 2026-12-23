#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>

namespace srpss_audio {

// A range coder: every number narrows the range it is found in by as much as it was likely. Bytes that are not there read
// as zeros. It looks up to four bytes ahead, and the encoders before 3.99 left out what of these decides nothing, so only
// more of them than that are told of.
class RangeDecoder {
public:
    void start(const uint8_t *from, const uint8_t *end)
    {
        at_ = from, end_ = end, missing_ = 0;
        last_ = byte();
        low_ = last_ >> 1, range_ = 128;
    }
    // One of 65536 places, for a number that is not equally likely at all of them. take() says how much of them it had.
    uint32_t place()
    {
        refill();
        range_ >>= 16;
        return low_ / range_;
    }
    void take(uint32_t first, uint32_t width) { low_ -= range_ * first, range_ *= width; }
    // Numbers below 2^n and below `count`, all of them equally likely.
    uint32_t bits(uint32_t n)
    {
        refill();
        range_ >>= n;
        return rest();
    }
    uint32_t below(uint32_t count)
    {
        refill();
        range_ /= count;
        return rest();
    }
    bool starved() const { return missing_ > 4; }

private:
    uint32_t byte()
    {
        if (at_ < end_)
            return *at_++;
        ++missing_;
        return 0;
    }
    // The first byte gives seven bits, so each one after it is split between two steps.
    void refill()
    {
        for (; range_ <= 0x800000u; range_ <<= 8) {
            last_ = (last_ << 8) | byte();
            low_ = (low_ << 8) | ((last_ >> 1) & 0xFF);
        }
    }
    uint32_t rest()
    {
        const uint32_t value = low_ / range_;
        low_ -= value * range_;
        return value;
    }

    const uint8_t *at_ = nullptr, *end_ = nullptr;
    uint32_t low_ = 0, range_ = 1, last_ = 0;
    uint32_t missing_ = 0;
};

// How likely the first part of a number is: 64 symbols share 65536 places, those at the end have one each.
struct ApeSymbols {
    std::array<uint32_t, 65> first {};
    std::array<uint8_t, 256> from {}; // the symbol at every 256th place, where a search begins

    template <size_t N>
    constexpr explicit ApeSymbols(const uint16_t (&head)[N])
    {
        for (size_t i = 0; i < first.size(); ++i)
            first[i] = i < N ? head[i] : first[i - 1] + 1;
        for (size_t i = 0, symbol = 0; i < from.size(); ++i) {
            while (first[symbol + 1] <= i * 256)
                ++symbol;
            from[i] = uint8_t(symbol);
        }
    }
};
inline constexpr uint16_t kEarlyHead[] = { 0, 14824, 28224, 39348, 47855, 53994, 58171, 60926, 62682, 63786, 64463, 64878, 65126,
                                           65276, 65365, 65419, 65450, 65469, 65480, 65487, 65491, 65493 };
inline constexpr uint16_t kHead[] = { 0, 19578, 36160, 48417, 56323, 60899, 63265, 64435, 64971, 65232, 65351, 65416, 65447, 65466,
                                      65476, 65482, 65485, 65488, 65490, 65491 };
inline constexpr ApeSymbols kEarlySymbols(kEarlyHead);
inline constexpr ApeSymbols kSymbols(kHead);
static_assert(kEarlySymbols.first[64] == 65536 && kSymbols.first[64] == 65536);

// The numbers of one channel. A number is a likely multiple of a size that follows the numbers before it, and a rest below
// that size. They are written without a sign: 0, 1, -1, 2, -2 and so on.
class ApeNumbers {
public:
    void start() { *this = {}; }

    // As version 3.99 and every later one writes them. A number of 32 bit sound may need 33 of them.
    int64_t next(RangeDecoder &in, bool &broken)
    {
        uint32_t size = std::max(sum_ / 32, 1u);
        uint32_t times = symbol(in, kSymbols, broken);
        if (times == kFar) {
            times = told(in);
            if (times == 1) { // too far even for this: it is told once more, in steps of a large size
                size = 32768;
                times = symbol(in, kSymbols, broken);
                times = times == kFar ? told(in) : times;
            }
        }
        uint32_t rest = 0;
        if (size < 65536) {
            rest = in.below(size);
        } else { // in two parts: the coder has no more than 16 bits for one
            const auto n = uint32_t(std::bit_width(size)) - 16;
            rest = in.below((size >> n) + 1) << n;
            rest += in.below(1u << n);
        }
        const uint64_t value = rest + uint64_t(times) * size;
        learn(value);
        return withSign(value);
    }

    // As the versions before 3.99 wrote them: all sizes are powers of two.
    int64_t nextEarly(RangeDecoder &in, bool &broken)
    {
        uint32_t times = symbol(in, kEarlySymbols, broken), n = power_ ? power_ - 1 : 0;
        if (times == kFar)
            times = 0, n = in.bits(5);
        uint64_t value = in.bits(std::min(n, 16u));
        if (n > 16)
            value |= uint64_t(in.bits(n - 16)) << 16;
        value += uint64_t(times) << n;
        learn(value);
        if (sum_ < least(power_))
            --power_;
        else if (power_ < 27 && sum_ >= least(power_ + 1))
            ++power_;
        return withSign(value);
    }

private:
    static constexpr uint32_t kFar = 63; // the last symbol: the multiple itself follows

    static uint32_t symbol(RangeDecoder &in, const ApeSymbols &symbols, bool &broken)
    {
        const uint32_t place = in.place();
        if (place > 65535) {
            broken = true;
            return 0;
        }
        uint32_t found = symbols.from[place >> 8];
        while (symbols.first[found + 1] <= place)
            ++found;
        in.take(symbols.first[found], symbols.first[found + 1] - symbols.first[found]);
        return found;
    }
    static uint32_t told(RangeDecoder &in)
    {
        const uint32_t high = in.bits(16);
        return (high << 16) | in.bits(16);
    }
    void learn(uint64_t value) { sum_ += uint32_t((value + 1) / 2) - ((sum_ + 16) >> 5); }
    static uint32_t least(uint32_t power) { return power ? 16u << power : 0; }
    static int64_t withSign(uint64_t value) { return value & 1 ? int64_t(value >> 1) + 1 : -int64_t(value >> 1); }

    uint32_t sum_ = 16384; // about 16 times the numbers' mean
    uint32_t power_ = 10;
};

} // namespace srpss_audio