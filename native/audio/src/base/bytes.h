#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace srpss_audio {

// Numbers as files store them. The caller has checked that the bytes are there.
inline uint16_t le16(const uint8_t *p) { return uint16_t(p[0] | (p[1] << 8)); }
inline uint32_t le32(const uint8_t *p)
{
    return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
inline uint64_t le64(const uint8_t *p) { return uint64_t(le32(p)) | (uint64_t(le32(p + 4)) << 32); }
inline uint16_t be16(const uint8_t *p) { return uint16_t((p[0] << 8) | p[1]); }
inline uint32_t be24(const uint8_t *p) { return (uint32_t(p[0]) << 16) | (uint32_t(p[1]) << 8) | uint32_t(p[2]); }
inline uint32_t be32(const uint8_t *p) { return (uint32_t(p[0]) << 24) | be24(p + 1); }
inline uint64_t be64(const uint8_t *p) { return (uint64_t(be32(p)) << 32) | be32(p + 4); }

inline bool isTag(const uint8_t *p, const char (&tag)[5]) { return std::memcmp(p, tag, 4) == 0; }

namespace detail {
template <typename T, T Polynomial>
constexpr std::array<T, 256> checksumTable()
{
    constexpr unsigned top = sizeof(T) * 8 - 1;
    std::array<T, 256> table {};
    for (unsigned i = 0; i < 256; ++i) {
        T value = T(T(i) << (top - 7));
        for (int bit = 0; bit < 8; ++bit)
            value = T(T(value << 1) ^ (((value >> top) & 1) ? Polynomial : T(0)));
        table[i] = value;
    }
    return table;
}
inline constexpr auto kCrc8 = checksumTable<uint8_t, 0x07>();
inline constexpr auto kCrc16 = checksumTable<uint16_t, 0x8005>();
inline constexpr auto kCrc32 = checksumTable<uint32_t, 0x04C11DB7u>();
} // namespace detail

// FLAC's header and frame checksums and Ogg's page checksum: highest bit first, starting from zero. Over data followed by
// its own checksum the first two come out as zero.
inline uint8_t crc8(uint8_t sum, const uint8_t *p, size_t n)
{
    while (n--)
        sum = detail::kCrc8[sum ^ *p++];
    return sum;
}
inline uint16_t crc16(uint16_t sum, const uint8_t *p, size_t n)
{
    while (n--)
        sum = uint16_t((sum << 8) ^ detail::kCrc16[(sum >> 8) ^ *p++]);
    return sum;
}
inline uint32_t crc32(uint32_t sum, const uint8_t *p, size_t n)
{
    while (n--)
        sum = (sum << 8) ^ detail::kCrc32[(sum >> 24) ^ *p++];
    return sum;
}

} // namespace srpss_audio
