#pragma once

#include <cstdint>

#include "../../base/bits.h"

namespace srpss_audio {

// What no formula gives of HE-AAC's second version (ISO/IEC 14496-3, 8.6.4): its six code books, the steps of its levels and where
// its bands lie. The numbers are taken from the tables of libxaac 0.1.14 (Copyright The Android Open Source Project, originally
// by Ittiam Systems, Apache License 2.0), in a form of our own.

// A code book as a tree. At each fork a bit says which way to go: to a fork further on, or, where the number is not above 0, to an
// end, whose symbol it is without its sign. The difference that is told is the symbol less half the book's size.
struct SbrFork {
    int8_t next[2];
};

inline uint32_t readTree(const SbrFork *book, Bits &in)
{
    int at = 0;
    do
        at = book[at].next[in.read(1)];
    while (at > 0);
    return uint32_t(-at);
}

namespace detail {

inline constexpr SbrFork kLevelInBand[] = {
    { { -14, 1 } }, { { 2, 3 } }, { { -15, -13 } }, { { 4, 5 } }, { { -16, -12 } }, { { 6, 7 } }, { { -17, -11 } },
    { { 8, 9 } }, { { -10, -18 } }, { { -19, 10 } }, { { -9, 11 } }, { { -20, 12 } }, { { -8, 13 } }, { { -7, 14 } },
    { { -21, 15 } }, { { 16, 17 } }, { { -22, -6 } }, { { 18, 19 } }, { { -23, -24 } }, { { 20, 21 } },
    { { -5, -25 } }, { { 22, 24 } }, { { -4, 23 } }, { { -3, 0 } }, { { 25, 26 } }, { { -1, -2 } }, { { -26, 27 } },
    { { -27, -28 } }
};
inline constexpr SbrFork kLevelInTime[] = {
    { { -14, 1 } }, { { -13, 2 } }, { { -15, 3 } }, { { -12, 4 } }, { { -16, 5 } }, { { -11, 6 } }, { { -17, 7 } },
    { { -10, 8 } }, { { -18, 9 } }, { { -9, 10 } }, { { -19, 11 } }, { { -8, 12 } }, { { -20, 13 } }, { { -21, 14 } },
    { { -7, 15 } }, { { 16, 17 } }, { { -22, -6 } }, { { 18, 21 } }, { { 19, 20 } }, { { -23, 0 } }, { { -1, -2 } },
    { { 22, 25 } }, { { 23, 24 } }, { { -3, -4 } }, { { -5, -24 } }, { { 26, 27 } }, { { -25, -26 } },
    { { -27, -28 } }
};
inline constexpr SbrFork kLevelFineInBand[] = {
    { { 1, -30 } }, { { 2, 4 } }, { { 3, -29 } }, { { -28, -32 } }, { { -31, 5 } }, { { 6, 7 } }, { { -27, -33 } },
    { { 8, 9 } }, { { -26, -34 } }, { { 10, 11 } }, { { -25, -35 } }, { { 12, 13 } }, { { -24, -36 } },
    { { 14, 18 } }, { { -37, 15 } }, { { 16, -22 } }, { { -40, 17 } }, { { -19, -41 } }, { { 19, 37 } },
    { { -38, 20 } }, { { 21, -21 } }, { { 22, 29 } }, { { 23, -18 } }, { { 24, -16 } }, { { 25, 28 } },
    { { 26, 27 } }, { { -9, -51 } }, { { -11, -49 } }, { { -13, -47 } }, { { -42, 30 } }, { { -44, 31 } },
    { { 32, -15 } }, { { 33, 34 } }, { { -12, -48 } }, { { 35, 36 } }, { { -4, -5 } }, { { -2, -3 } },
    { { 38, -23 } }, { { -39, 39 } }, { { 40, -20 } }, { { 41, 50 } }, { { 42, -17 } }, { { -45, 43 } },
    { { 44, 47 } }, { { 45, 46 } }, { { -8, -52 } }, { { -6, -7 } }, { { 48, 49 } }, { { -55, -56 } },
    { { -53, -54 } }, { { -43, 51 } }, { { 52, 59 } }, { { 53, 56 } }, { { 54, 55 } }, { { -59, -60 } },
    { { -57, -58 } }, { { 57, 58 } }, { { 0, -1 } }, { { -10, -50 } }, { { -14, -46 } }
};
inline constexpr SbrFork kLevelFineInTime[] = {
    { { 1, -30 } }, { { -31, 2 } }, { { 3, -29 } }, { { 4, 59 } }, { { 5, 7 } }, { { 6, -27 } }, { { -26, -34 } },
    { { -33, 8 } }, { { 9, 11 } }, { { -35, 10 } }, { { -24, -36 } }, { { 12, 41 } }, { { 13, 20 } }, { { 14, -23 } },
    { { -39, 15 } }, { { -41, 16 } }, { { 17, -17 } }, { { 18, 19 } }, { { -9, -10 } }, { { -48, -49 } },
    { { -37, 21 } }, { { 22, 40 } }, { { 23, 29 } }, { { -43, 24 } }, { { 25, 26 } }, { { -11, -12 } },
    { { 27, 28 } }, { { -4, -56 } }, { { -2, -3 } }, { { 30, 37 } }, { { 31, 34 } }, { { 32, 33 } }, { { -59, -60 } },
    { { -57, -58 } }, { { 35, 36 } }, { { 0, -1 } }, { { -5, -55 } }, { { 38, -15 } }, { { 39, -13 } },
    { { -6, -54 } }, { { -20, -40 } }, { { 42, -25 } }, { { 43, 44 } }, { { -22, -38 } }, { { 45, 52 } },
    { { 46, 50 } }, { { 47, -18 } }, { { -45, 48 } }, { { -47, 49 } }, { { -7, -53 } }, { { -42, 51 } },
    { { -16, -44 } }, { { 53, -21 } }, { { 54, -19 } }, { { 55, 57 } }, { { 56, -14 } }, { { -8, -52 } },
    { { -46, 58 } }, { { -50, -51 } }, { { -28, -32 } }
};
inline constexpr SbrFork kLikenessInBand[] = {
    { { -7, 1 } }, { { -8, 2 } }, { { -6, 3 } }, { { -9, 4 } }, { { -5, 5 } }, { { -10, 6 } }, { { -4, 7 } },
    { { -11, 8 } }, { { -12, 9 } }, { { -3, 10 } }, { { -13, 11 } }, { { -2, 12 } }, { { -14, 13 } }, { { -1, 0 } }
};
inline constexpr SbrFork kLikenessInTime[] = {
    { { -7, 1 } }, { { -8, 2 } }, { { -6, 3 } }, { { -9, 4 } }, { { -5, 5 } }, { { -10, 6 } }, { { -4, 7 } },
    { { -11, 8 } }, { { -3, 9 } }, { { -12, 10 } }, { { -2, 11 } }, { { -13, 12 } }, { { -1, 13 } }, { { 0, -14 } }
};

// Every way ends, and every symbol has one: each fork leads forwards, each is reached once, and no symbol is there twice.
template <uint32_t N>
constexpr bool isWhole(const SbrFork (&book)[N])
{
    bool reached[N + 1] = { true }, told[N + 1] = {};
    for (uint32_t i = 0; i < N; ++i)
        for (const int next : book[i].next) {
            if (next > 0 ? next <= int(i) || next >= int(N) || reached[next] : -next > int(N) || told[-next])
                return false;
            (next > 0 ? reached[next] : told[-next]) = true;
        }
    return true;
}
static_assert(isWhole(kLevelInBand) && isWhole(kLevelInTime) && isWhole(kLevelFineInBand) && isWhole(kLevelFineInTime)
              && isWhole(kLikenessInBand) && isWhole(kLikenessInTime));

} // namespace detail

// By whether the levels are told in the finer steps, and by whether a difference is one of time or of bands.
inline constexpr const SbrFork *kPlaceBooks[2][2] = { { detail::kLevelInBand, detail::kLevelInTime },
                                                      { detail::kLevelFineInBand, detail::kLevelFineInTime } };
inline constexpr const SbrFork *kLikenessBooks[2] = { detail::kLikenessInBand, detail::kLikenessInTime };

// How many steps there are on each side of the middle, and how many decibels one side is louder than the other at each.
inline constexpr int kPlaceMost[2] = { 7, 15 };
inline constexpr uint8_t kPlaceDecibels[2][16] = { { 0, 2, 4, 7, 10, 14, 18, 25 }, { 0, 2, 4, 6, 8, 10, 13, 16, 19, 22, 25, 30, 35, 40, 45, 50 } };

// Where a file's 20 or 34 bands lie among those of the filterbank; if it has 10, each is two of the 20. The lowest ones are narrower
// than a band of the filterbank: `inside` says how many of them share each. Of the others, one goes from each edge to the next.
struct SbrPlaceBands {
    uint8_t shared;
    uint8_t inside[5];
    uint8_t edges[19];
};
inline constexpr SbrPlaceBands kPlaceBands[2] = {
    { 3, { 4, 2, 2 }, { 3, 4, 5, 6, 7, 8, 9, 11, 14, 18, 23, 35, 64 } },
    { 5, { 6, 4, 2, 2, 2 }, { 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 21, 24, 27, 30, 33, 37, 41, 64 } },
};

} // namespace srpss_audio
