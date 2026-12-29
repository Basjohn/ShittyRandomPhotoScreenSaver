#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace srpss_audio {

// The sum that Monkey's Audio keeps of a whole file: MD5 (RFC 1321). A copy goes on from where the first one was.
class Md5 {
public:
    using Value = std::array<uint8_t, 16>;

    void add(const uint8_t *bytes, size_t count)
    {
        count_ += count;
        while (count > 0) {
            const size_t part = std::min(count, sizeof(block_) - held_);
            std::memcpy(block_ + held_, bytes, part);
            held_ += part, bytes += part, count -= part;
            if (held_ == sizeof(block_))
                mix();
        }
    }

    // Nothing may be added behind it.
    Value finish()
    {
        const uint64_t bits = count_ * 8;
        const uint8_t begins = 0x80, empty = 0;
        add(&begins, 1);
        while (held_ != sizeof(block_) - sizeof(bits))
            add(&empty, 1);
        std::memcpy(block_ + held_, &bits, sizeof(bits)); // both of our systems keep the lowest byte first
        mix();
        Value value;
        std::memcpy(value.data(), state_, value.size());
        return value;
    }

private:
    void mix()
    {
        static constexpr int kTurns[4][4] = { { 7, 12, 17, 22 }, { 5, 9, 14, 20 }, { 4, 11, 16, 23 }, { 6, 10, 15, 21 } };
        static const std::array<uint32_t, 64> kSines = [] {
            std::array<uint32_t, 64> all {};
            for (size_t i = 0; i < all.size(); ++i)
                all[i] = uint32_t(std::floor(std::abs(std::sin(double(i + 1))) * 4294967296.0));
            return all;
        }();
        uint32_t words[16];
        std::memcpy(words, block_, sizeof(words));
        uint32_t a = state_[0], b = state_[1], c = state_[2], d = state_[3];
        for (uint32_t i = 0; i < 64; ++i) {
            const uint32_t round = i / 16;
            const uint32_t f = round == 0 ? (b & c) | (~b & d) : round == 1 ? (d & b) | (~d & c) : round == 2 ? b ^ c ^ d : c ^ (b | ~d);
            const uint32_t word = words[(round == 0 ? i : round == 1 ? 5 * i + 1 : round == 2 ? 3 * i + 5 : 7 * i) % 16];
            const uint32_t turned = std::rotl(a + f + kSines[i] + word, kTurns[round][i % 4]);
            a = d, d = c, c = b, b += turned;
        }
        state_[0] += a, state_[1] += b, state_[2] += c, state_[3] += d;
        held_ = 0;
    }

    uint32_t state_[4] = { 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476 };
    uint8_t block_[64] = {};
    size_t held_ = 0;
    uint64_t count_ = 0;
};

} // namespace srpss_audio
