#include "picture.h"

#include <algorithm>
#include <cstring>

#include "../base/bytes.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kMostSide = 1u << 20; // pixels: more is no size
constexpr int kMostPieces = 200;         // of a JPEG in front of its size. A profile of colours may fill some dozens

// A JPEG is a row of pieces, each with a mark and its length. One of a dozen kinds of them has the size.
void sizeOfJpeg(const Look &look, uint64_t at, uint64_t end, PictureHead &head)
{
    at += 2;
    for (int i = 0; i < kMostPieces && at + 9 <= end; ++i) {
        const uint8_t *const p = look(at, 9);
        if (!p || p[0] != 0xFF)
            return;
        const uint8_t mark = p[1];
        if (mark == 0xFF) { // any number of these may stand in front of a mark
            ++at;
        } else if (mark >= 0xC0 && mark <= 0xCF && mark != 0xC4 && mark != 0xC8 && mark != 0xCC) {
            head.height = be16(p + 5), head.width = be16(p + 7);
            return;
        } else if (mark == 0xD9 || mark == 0xDA) {
            return; // the picture itself
        } else {
            at += 2 + (mark == 0x01 || (mark >= 0xD0 && mark <= 0xD8) ? 0 : uint64_t(be16(p + 2)));
        }
    }
}

} // namespace

PictureHead pictureHead(const Look &look, uint64_t at, uint64_t size)
{
    uint8_t p[32] = {};
    const auto n = size_t(std::min<uint64_t>(size, sizeof p));
    const uint8_t *const first = n ? look(at, n) : nullptr;
    if (!first)
        return {};
    std::copy_n(first, n, p);
    PictureHead head;
    if (std::memcmp(p, "\xFF\xD8\xFF", 3) == 0) {
        head.kind = PictureKind::Jpeg;
        sizeOfJpeg(look, at, at + size, head);
    } else if (std::memcmp(p, "\x89PNG\r\n\x1A\n", 8) == 0) {
        head.kind = PictureKind::Png;
        if (std::memcmp(p + 12, "IHDR", 4) == 0)
            head.width = be32(p + 16), head.height = be32(p + 20);
    } else if (std::memcmp(p, "GIF87a", 6) == 0 || std::memcmp(p, "GIF89a", 6) == 0) {
        head = { PictureKind::Gif, le16(p + 6), le16(p + 8) };
    } else if (std::memcmp(p, "RIFF", 4) == 0 && std::memcmp(p + 8, "WEBP", 4) == 0) {
        head.kind = PictureKind::WebP;
        if (std::memcmp(p + 12, "VP8 ", 4) == 0 && std::memcmp(p + 23, "\x9D\x01\x2A", 3) == 0)
            head.width = le16(p + 26) & 0x3FFFu, head.height = le16(p + 28) & 0x3FFFu;
        else if (std::memcmp(p + 12, "VP8L", 4) == 0 && p[20] == 0x2F)
            head.width = 1 + (le32(p + 21) & 0x3FFF), head.height = 1 + ((le32(p + 21) >> 14) & 0x3FFF);
        else if (std::memcmp(p + 12, "VP8X", 4) == 0)
            head.width = 1 + (le32(p + 24) & 0xFFFFFF), head.height = 1 + (le32(p + 27) & 0xFFFFFF);
    } else if (std::memcmp(p, "BM", 2) == 0 && le32(p + 14) >= 12 && le32(p + 14) <= 124) {
        const uint32_t height = le32(p + 22); // below 0: its lines stand from top to bottom
        head = { PictureKind::Bmp, le32(p + 18), height > 0x80000000u ? 0u - height : height };
        if (le32(p + 14) == 12) // the first kind, with shorter numbers
            head.width = le16(p + 18), head.height = le16(p + 20);
    }
    if (head.width == 0 || head.height == 0 || head.width > kMostSide || head.height > kMostSide)
        head.width = head.height = 0;
    return head;
}

} // namespace srpss_audio
