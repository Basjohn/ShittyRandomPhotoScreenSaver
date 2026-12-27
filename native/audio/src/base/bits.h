#pragma once

#include "bytes.h"

namespace srpss_audio {

// Reads a packet bit by bit, highest first. Behind its end there are zeros, and past() tells that some were read.
class Bits {
public:
    Bits(const uint8_t *bytes, size_t n) : bytes_(bytes), size_(n) { }

    uint32_t peek(uint32_t n) const // 1 to 32
    {
        const uint64_t first = at_ >> 3;
        uint64_t word = 0;
        if (first + 8 <= size_)
            word = be64(bytes_ + first);
        else
            for (uint64_t i = first; i < first + 8; ++i)
                word = (word << 8) | (i < size_ ? bytes_[i] : 0u);
        return uint32_t((word << (at_ & 7)) >> (64 - n));
    }
    uint32_t read(uint32_t n)
    {
        const uint32_t value = peek(n);
        at_ += n;
        return value;
    }
    void skip(uint64_t n) { at_ += n; }
    void align() { at_ = (at_ + 7) & ~uint64_t(7); }
    uint64_t bytes() const { return (at_ + 7) >> 3; } // that have been begun
    uint64_t at() const { return at_; } // how many bits have been read
    bool past() const { return at_ > size_ * 8; }
    // Nothing is left but zeros.
    bool done()
    {
        for (; at_ < size_ * 8; ++at_)
            if (peek(1))
                return false;
        return true;
    }

private:
    const uint8_t *bytes_;
    uint64_t size_, at_ = 0;
};

} // namespace srpss_audio
