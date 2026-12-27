#pragma once

#include <cstdint>

#include "../../base/bits.h"

namespace srpss_audio {

// The numbers of ISO/IEC 14496-3 that no formula gives: its code books and bands. They are taken from the tables of libxaac
// 0.1.14 (Copyright The Android Open Source Project, originally by Ittiam Systems, Apache License 2.0), in a form of our
// own. In all of these books shorter codes are smaller numbers and no code is left over. So it is enough to know how many
// codes there are of each length, and what each code stands for, from the smallest on.
struct AacBook {
    uint8_t counts[21]; // of the codes, by their length in bits
    const uint16_t *symbols;

    uint32_t read(Bits &in) const
    {
        const uint32_t next = in.peek(20);
        uint32_t first = 0; // code of this length
        const uint16_t *symbol = symbols;
        for (uint32_t n = 1;; ++n) {
            const uint32_t code = (next >> (20 - n)) - (first <<= 1);
            if (code < counts[n]) {
                in.skip(n);
                return symbol[code];
            }
            first += counts[n], symbol += counts[n];
        }
    }
};

namespace detail {

inline constexpr uint16_t kAacSymbols1[] = {
    40, 67, 13, 39, 49, 41, 37, 43, 31, 58, 22, 38, 46, 34, 42, 76, 36, 4, 28, 64, 48, 16, 44, 70, 32, 52, 50, 10, 68,
    12, 66, 14, 30, 73, 19, 61, 51, 47, 35, 33, 55, 65, 45, 25, 15, 7, 29, 59, 57, 21, 1, 27, 53, 69, 77, 23, 79, 5, 9,
    75, 63, 11, 3, 17, 71, 60, 20, 24, 56, 80, 8, 72, 6, 0, 74, 62, 26, 18, 2, 54, 78
};
inline constexpr uint16_t kAacSymbols2[] = {
    40, 67, 13, 41, 37, 39, 31, 43, 49, 34, 22, 46, 42, 48, 38, 12, 58, 64, 4, 36, 70, 68, 32, 16, 50, 28, 14, 30, 10,
    76, 52, 44, 66, 47, 65, 19, 33, 61, 75, 71, 25, 29, 79, 15, 1, 11, 55, 73, 59, 21, 7, 17, 5, 3, 27, 69, 63, 45, 53,
    23, 9, 51, 57, 35, 77, 60, 20, 56, 0, 24, 26, 80, 6, 62, 18, 8, 72, 54, 2, 74, 78
};
inline constexpr uint16_t kAacSymbols3[] = {
    0, 27, 1, 9, 3, 36, 4, 12, 10, 30, 13, 28, 39, 40, 31, 37, 54, 2, 5, 63, 48, 7, 16, 45, 14, 66, 6, 21, 15, 18, 11,
    57, 49, 22, 42, 43, 46, 33, 34, 19, 67, 41, 64, 32, 8, 17, 75, 51, 29, 55, 25, 72, 52, 38, 58, 44, 76, 24, 23, 35,
    73, 69, 78, 26, 79, 70, 50, 53, 20, 60, 47, 61, 68, 65, 80, 77, 71, 59, 56, 74, 62
};
inline constexpr uint16_t kAacSymbols4[] = {
    40, 13, 37, 39, 31, 27, 36, 0, 4, 30, 28, 12, 1, 10, 3, 9, 67, 43, 49, 41, 66, 64, 48, 58, 16, 14, 42, 22, 32, 46,
    38, 34, 63, 57, 45, 55, 11, 21, 5, 15, 19, 29, 7, 33, 54, 2, 18, 6, 52, 76, 70, 44, 50, 68, 51, 75, 69, 25, 17, 73,
    23, 61, 35, 79, 47, 59, 65, 53, 71, 77, 24, 72, 8, 60, 20, 56, 80, 26, 78, 74, 62
};
inline constexpr uint16_t kAacSymbols5[] = {
    40, 31, 49, 41, 39, 48, 32, 30, 50, 22, 42, 58, 38, 21, 59, 29, 51, 23, 57, 33, 47, 13, 67, 37, 43, 12, 52, 68, 28,
    14, 66, 46, 34, 24, 60, 20, 56, 11, 65, 25, 55, 69, 61, 15, 19, 36, 4, 77, 76, 3, 44, 75, 27, 53, 35, 5, 45, 64,
    10, 16, 26, 2, 78, 54, 62, 70, 6, 18, 74, 63, 1, 7, 71, 17, 79, 73, 9, 72, 8, 80, 0
};
inline constexpr uint16_t kAacSymbols6[] = {
    40, 49, 39, 41, 31, 50, 32, 48, 30, 57, 59, 23, 21, 22, 33, 58, 47, 51, 38, 29, 42, 56, 24, 20, 60, 14, 68, 66, 34,
    12, 52, 46, 28, 67, 13, 37, 43, 69, 11, 25, 61, 65, 55, 19, 15, 70, 64, 10, 16, 45, 27, 77, 5, 3, 53, 75, 35, 36,
    6, 2, 62, 18, 4, 78, 74, 26, 76, 54, 44, 9, 17, 63, 73, 71, 79, 7, 1, 80, 8, 0, 72
};
inline constexpr uint16_t kAacSymbols7[] = {
    0, 8, 1, 9, 17, 10, 16, 2, 25, 11, 18, 24, 3, 19, 26, 12, 33, 13, 41, 27, 20, 4, 32, 34, 21, 42, 5, 49, 40, 14, 35,
    29, 28, 43, 22, 50, 15, 30, 6, 48, 36, 57, 37, 58, 44, 51, 23, 59, 52, 45, 38, 31, 56, 7, 53, 46, 60, 39, 47, 61,
    62, 54, 55, 63
};
inline constexpr uint16_t kAacSymbols8[] = {
    9, 17, 8, 10, 1, 18, 0, 16, 2, 25, 11, 26, 19, 27, 33, 12, 34, 20, 24, 3, 35, 28, 42, 41, 21, 13, 43, 29, 36, 44,
    4, 37, 32, 22, 50, 49, 14, 30, 51, 45, 40, 52, 5, 38, 57, 58, 23, 53, 59, 15, 46, 31, 54, 60, 48, 39, 6, 61, 62,
    55, 47, 56, 7, 63
};
inline constexpr uint16_t kAacSymbols9[] = {
    0, 13, 1, 14, 27, 15, 26, 2, 40, 28, 16, 39, 3, 29, 41, 17, 53, 30, 18, 54, 42, 4, 52, 66, 31, 19, 43, 67, 79, 55,
    5, 32, 65, 20, 44, 21, 105, 56, 68, 80, 92, 6, 106, 34, 45, 33, 57, 118, 22, 93, 78, 69, 81, 107, 7, 119, 47, 58,
    46, 8, 131, 82, 35, 70, 104, 91, 94, 132, 120, 108, 23, 95, 83, 71, 60, 59, 48, 144, 73, 117, 109, 133, 36, 9, 145,
    121, 84, 157, 61, 110, 24, 122, 134, 72, 96, 37, 25, 158, 146, 49, 74, 85, 111, 147, 10, 97, 159, 130, 135, 62, 86,
    38, 123, 124, 63, 143, 87, 50, 75, 112, 99, 161, 51, 148, 98, 160, 149, 136, 64, 100, 76, 11, 162, 88, 156, 137,
    77, 101, 125, 12, 150, 113, 126, 138, 102, 163, 89, 115, 151, 103, 90, 114, 139, 116, 127, 128, 129, 141, 165, 140,
    152, 164, 153, 166, 167, 142, 154, 155, 168
};
inline constexpr uint16_t kAacSymbols10[] = {
    14, 15, 27, 28, 13, 1, 16, 41, 40, 29, 42, 26, 2, 30, 54, 17, 53, 0, 55, 43, 39, 3, 56, 31, 67, 18, 66, 68, 44, 69,
    57, 80, 32, 81, 52, 79, 4, 19, 45, 70, 82, 58, 83, 93, 46, 33, 71, 106, 94, 65, 92, 5, 105, 20, 107, 95, 59, 34,
    84, 96, 21, 47, 108, 60, 72, 109, 73, 97, 85, 119, 78, 86, 120, 48, 118, 35, 6, 110, 121, 61, 132, 22, 98, 111,
    122, 99, 133, 74, 134, 36, 131, 49, 123, 87, 104, 62, 91, 145, 100, 146, 136, 23, 144, 124, 7, 112, 135, 50, 75,
    113, 148, 8, 147, 37, 101, 88, 137, 63, 24, 158, 125, 159, 149, 76, 160, 150, 161, 51, 89, 117, 138, 130, 157, 9,
    64, 126, 162, 38, 114, 127, 25, 151, 163, 102, 77, 90, 139, 115, 164, 10, 103, 143, 140, 152, 153, 11, 154, 128,
    141, 156, 116, 165, 142, 129, 155, 167, 12, 166, 168
};
inline constexpr uint16_t kAacSymbols11[] = {
    0, 18, 288, 17, 1, 35, 19, 36, 20, 52, 53, 34, 37, 2, 54, 69, 21, 70, 38, 71, 55, 51, 3, 86, 87, 39, 72, 22, 88,
    56, 89, 73, 104, 40, 103, 105, 57, 23, 84, 67, 277, 275, 276, 106, 278, 68, 74, 4, 50, 90, 101, 279, 274, 280, 41,
    121, 58, 107, 91, 118, 282, 122, 120, 281, 135, 33, 24, 75, 283, 123, 284, 152, 273, 108, 169, 42, 92, 186, 285,
    139, 138, 59, 85, 286, 203, 124, 76, 109, 125, 5, 140, 287, 220, 25, 137, 254, 93, 237, 60, 141, 126, 43, 142, 155,
    156, 271, 77, 110, 102, 157, 94, 143, 127, 26, 173, 6, 172, 154, 158, 78, 44, 159, 61, 111, 174, 144, 175, 160,
    190, 27, 119, 176, 128, 62, 95, 171, 79, 189, 223, 112, 224, 45, 272, 96, 192, 191, 161, 129, 145, 16, 81, 7, 64,
    193, 222, 225, 207, 47, 226, 146, 113, 178, 177, 240, 208, 28, 80, 188, 63, 30, 206, 130, 65, 97, 98, 242, 82, 194,
    241, 209, 227, 210, 136, 195, 46, 162, 243, 115, 180, 257, 147, 163, 244, 179, 99, 196, 239, 48, 114, 29, 229, 8,
    228, 131, 211, 132, 258, 205, 116, 49, 260, 259, 31, 164, 83, 245, 149, 230, 148, 100, 66, 181, 197, 212, 261, 262,
    150, 256, 133, 153, 9, 166, 165, 213, 246, 183, 247, 214, 117, 134, 167, 263, 198, 201, 32, 182, 184, 232, 231,
    200, 199, 151, 249, 233, 217, 264, 248, 170, 215, 168, 10, 216, 187, 218, 185, 234, 13, 250, 265, 266, 202, 251,
    221, 11, 235, 267, 268, 219, 238, 252, 236, 204, 253, 14, 12, 269, 255, 15, 270
};
inline constexpr uint16_t kAacFactorSymbols[] = {
    60, 59, 61, 58, 62, 57, 63, 56, 64, 55, 65, 66, 54, 67, 53, 68, 52, 69, 51, 70, 50, 49, 71, 72, 48, 73, 47, 74, 46,
    76, 75, 77, 78, 45, 43, 44, 79, 42, 41, 80, 40, 81, 39, 82, 38, 83, 37, 35, 85, 33, 36, 34, 84, 32, 87, 89, 30, 31,
    86, 29, 26, 27, 28, 24, 88, 25, 22, 23, 90, 21, 19, 3, 1, 2, 0, 98, 99, 100, 101, 102, 117, 97, 91, 92, 93, 94, 95,
    96, 104, 111, 112, 113, 114, 115, 116, 110, 105, 106, 107, 108, 109, 118, 6, 8, 9, 10, 5, 103, 120, 119, 4, 7, 15,
    16, 18, 20, 17, 11, 12, 14, 13
};

// Whether the codes of a book leave none over, so that whatever bits come are one of them.
template <uint32_t Size>
constexpr bool isWhole(const AacBook &book, const uint16_t (&symbols)[Size])
{
    uint32_t used = 0, count = 0;
    bool there[Size] = {};
    for (uint32_t n = 1; n <= 20; ++n)
        used += uint32_t(book.counts[n]) << (20 - n), count += book.counts[n];
    for (const uint16_t symbol : symbols)
        there[symbol] = true;
    for (const bool one : there)
        used += one ? 0 : 1;
    return used == 1u << 20 && count == Size && book.symbols == symbols;
}

} // namespace detail

// Books 1 to 11 of the spectrum; 0 is an empty band.
inline constexpr AacBook kAacBooks[12] = {
    {},
    { { 0, 1, 0, 0, 0, 8, 0, 24, 0, 24, 8, 16, 0, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols1 },
    { { 0, 0, 0, 1, 1, 7, 24, 15, 19, 14, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols2 },
    { { 0, 1, 0, 0, 4, 2, 6, 3, 5, 15, 15, 8, 9, 3, 3, 5, 2, 0, 0, 0 }, detail::kAacSymbols3 },
    { { 0, 0, 0, 0, 10, 6, 0, 9, 21, 8, 14, 11, 2, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols4 },
    { { 0, 1, 0, 0, 4, 4, 0, 4, 12, 12, 12, 18, 10, 4, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols5 },
    { { 0, 0, 0, 0, 9, 0, 16, 13, 8, 23, 8, 4, 0, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols6 },
    { { 0, 1, 0, 2, 1, 0, 4, 5, 10, 14, 15, 8, 4, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols7 },
    { { 0, 0, 0, 1, 5, 7, 10, 14, 15, 8, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols8 },
    { { 0, 1, 0, 2, 1, 0, 4, 3, 8, 11, 20, 31, 38, 32, 14, 4, 0, 0, 0, 0 }, detail::kAacSymbols9 },
    { { 0, 0, 0, 0, 3, 8, 14, 17, 25, 31, 41, 22, 8, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols10 },
    { { 0, 0, 0, 0, 2, 6, 7, 16, 59, 55, 95, 43, 6, 0, 0, 0, 0, 0, 0, 0 }, detail::kAacSymbols11 },
};
// The steps between scale factors, 60 being none.
inline constexpr AacBook kAacFactorBook = {
    { 0, 1, 0, 1, 3, 2, 4, 3, 5, 4, 6, 6, 6, 5, 8, 4, 7, 3, 7, 46 }, detail::kAacFactorSymbols
};
static_assert(detail::isWhole(kAacBooks[1], detail::kAacSymbols1)
              && detail::isWhole(kAacBooks[2], detail::kAacSymbols2)
              && detail::isWhole(kAacBooks[3], detail::kAacSymbols3)
              && detail::isWhole(kAacBooks[4], detail::kAacSymbols4)
              && detail::isWhole(kAacBooks[5], detail::kAacSymbols5)
              && detail::isWhole(kAacBooks[6], detail::kAacSymbols6)
              && detail::isWhole(kAacBooks[7], detail::kAacSymbols7)
              && detail::isWhole(kAacBooks[8], detail::kAacSymbols8)
              && detail::isWhole(kAacBooks[9], detail::kAacSymbols9)
              && detail::isWhole(kAacBooks[10], detail::kAacSymbols10)
              && detail::isWhole(kAacBooks[11], detail::kAacSymbols11)
              && detail::isWhole(kAacFactorBook, detail::kAacFactorSymbols));

namespace detail {
// How wide the bands are, up to 1024 for long blocks and 128 for short ones.
inline constexpr uint8_t kLong96[] = {
    4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 12, 12, 12, 12, 12, 16, 16, 24, 28, 36, 44, 64, 64, 64,
    64, 64, 64, 64, 64, 64, 64, 64
};
inline constexpr uint8_t kShort96[] = {
    4, 4, 4, 4, 4, 4, 8, 8, 8, 16, 28, 36
};
inline constexpr uint8_t kLong64[] = {
    4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 12, 12, 12, 16, 16, 16, 20, 24, 24, 28, 36, 40, 40, 40, 40,
    40, 40, 40, 40, 40, 40, 40, 40, 40, 40, 40, 40, 40, 40
};
inline constexpr uint8_t kLong48[] = {
    4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 8, 8, 12, 12, 12, 12, 16, 16, 20, 20, 24, 24, 28, 28, 32, 32, 32, 32,
    32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 96
};
inline constexpr uint8_t kShort48[] = {
    4, 4, 4, 4, 4, 8, 8, 8, 12, 12, 12, 16, 16, 16
};
inline constexpr uint8_t kLong32[] = {
    4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 8, 8, 12, 12, 12, 12, 16, 16, 20, 20, 24, 24, 28, 28, 32, 32, 32, 32,
    32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32
};
inline constexpr uint8_t kLong24[] = {
    4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 12, 12, 12, 12, 16, 16, 16, 20, 20, 24, 24, 28, 28,
    32, 36, 36, 40, 44, 48, 52, 52, 64, 64, 64, 64, 64
};
inline constexpr uint8_t kShort24[] = {
    4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 12, 12, 16, 16, 20
};
inline constexpr uint8_t kLong16[] = {
    8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 12, 12, 12, 12, 12, 12, 12, 12, 12, 16, 16, 16, 16, 20, 20, 20, 24, 24, 28, 28,
    32, 36, 40, 40, 44, 48, 52, 56, 60, 64, 64, 64
};
inline constexpr uint8_t kShort16[] = {
    4, 4, 4, 4, 4, 4, 4, 4, 8, 8, 12, 12, 16, 20, 20
};
inline constexpr uint8_t kLong8[] = {
    12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 16, 16, 16, 16, 16, 16, 16, 20, 20, 20, 20, 24, 24, 24, 28, 28,
    32, 36, 36, 40, 44, 48, 52, 56, 60, 64, 80
};
inline constexpr uint8_t kShort8[] = {
    4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 12, 16, 20, 20
};
} // namespace detail

// What belongs to a sampling rate: its bands, and how many of them TNS may shape, in long and in short blocks.
struct AacRate {
    uint32_t rate;
    const uint8_t *widths[2];
    uint8_t shaped[2];
};
inline constexpr AacRate kAacRates[] = {
    { 96000, { detail::kLong96, detail::kShort96 }, { 31, 9 } },
    { 88200, { detail::kLong96, detail::kShort96 }, { 31, 9 } },
    { 64000, { detail::kLong64, detail::kShort96 }, { 34, 10 } },
    { 48000, { detail::kLong48, detail::kShort48 }, { 40, 14 } },
    { 44100, { detail::kLong48, detail::kShort48 }, { 42, 14 } },
    { 32000, { detail::kLong32, detail::kShort48 }, { 51, 14 } },
    { 24000, { detail::kLong24, detail::kShort24 }, { 46, 14 } },
    { 22050, { detail::kLong24, detail::kShort24 }, { 46, 14 } },
    { 16000, { detail::kLong16, detail::kShort16 }, { 42, 14 } },
    { 12000, { detail::kLong16, detail::kShort16 }, { 42, 14 } },
    { 11025, { detail::kLong16, detail::kShort16 }, { 42, 14 } },
    { 8000, { detail::kLong8, detail::kShort8 }, { 39, 14 } },
    { 7350, { detail::kLong8, detail::kShort8 }, { 39, 14 } },
};

} // namespace srpss_audio
