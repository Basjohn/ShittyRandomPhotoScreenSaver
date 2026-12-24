#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstring>

namespace srpss_audio {

// 16 bytes that stand for any number of them: BLAKE2b (RFC 7693) with a digest of 128 bits, as Python's
// hashlib.blake2b(data, digest_size=16) gives it. However the bytes are cut into pieces, the digest is the same.
class Digest {
public:
    using Value = std::array<uint8_t, 16>;

    Digest() { state_[0] ^= 0x01010000 ^ sizeof(Value); }

    void add(const uint8_t *bytes, size_t count)
    {
        while (count > 0) {
            if (held_ == sizeof(block_)) // the last one is mixed in another way, so it waits until more has come
                mix(false);
            const size_t part = std::min(count, sizeof(block_) - held_);
            std::memcpy(block_ + held_, bytes, part);
            held_ += part, bytes += part, count -= part;
        }
    }

    // Nothing may be added behind it.
    Value finish()
    {
        std::memset(block_ + held_, 0, sizeof(block_) - held_);
        mix(true);
        Value value;
        std::memcpy(value.data(), state_, value.size());
        return value;
    }

private:
    static constexpr uint64_t kStart[8] = { 0x6A09E667F3BCC908, 0xBB67AE8584CAA73B, 0x3C6EF372FE94F82B, 0xA54FF53A5F1D36F1,
                                            0x510E527FADE682D1, 0x9B05688C2B3E6C1F, 0x1F83D9ABFB41BD6B, 0x5BE0CD19137E2179 };
    static constexpr uint8_t kOrder[10][16] = {
        { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 }, { 14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3 },
        { 11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4 }, { 7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8 },
        { 9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13 }, { 2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9 },
        { 12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11 }, { 13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10 },
        { 6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5 }, { 10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0 },
    };

    void mix(bool last)
    {
        uint64_t words[16], v[16];
        std::memcpy(words, block_, sizeof(words)); // both of our systems keep the lowest byte first
        std::copy_n(state_, 8, v);
        std::copy_n(kStart, 8, v + 8);
        count_ += held_;
        held_ = 0;
        v[12] ^= count_;
        v[14] ^= last ? ~uint64_t(0) : 0;
        const auto turn = [&v](int a, int b, int c, int d, uint64_t one, uint64_t two) {
            v[a] += v[b] + one, v[d] = std::rotr(v[d] ^ v[a], 32);
            v[c] += v[d], v[b] = std::rotr(v[b] ^ v[c], 24);
            v[a] += v[b] + two, v[d] = std::rotr(v[d] ^ v[a], 16);
            v[c] += v[d], v[b] = std::rotr(v[b] ^ v[c], 63);
        };
        for (int round = 0; round < 12; ++round) {
            const uint8_t *at = kOrder[round % 10];
            for (int i = 0; i < 4; ++i, at += 2)
                turn(i, 4 + i, 8 + i, 12 + i, words[at[0]], words[at[1]]);
            for (int i = 0; i < 4; ++i, at += 2)
                turn(i, 4 + (i + 1) % 4, 8 + (i + 2) % 4, 12 + (i + 3) % 4, words[at[0]], words[at[1]]);
        }
        for (int i = 0; i < 8; ++i)
            state_[i] ^= v[i] ^ v[i + 8];
    }

    uint64_t state_[8] = { kStart[0], kStart[1], kStart[2], kStart[3], kStart[4], kStart[5], kStart[6], kStart[7] };
    uint8_t block_[128] = {};
    size_t held_ = 0;
    uint64_t count_ = 0;
};

} // namespace srpss_audio
