#pragma once

#include <cstdint>

#include "tags.h"

namespace srpss_audio {

enum class PictureKind : uint8_t { None, Jpeg, Png, Gif, WebP, Bmp };

// What the first bytes of a picture say of it. It is never unpacked here.
struct PictureHead {
    PictureKind kind = PictureKind::None; // None: it is no picture of a kind that is known here
    uint32_t width = 0, height = 0;       // in pixels. 0: that cannot be told
};
PictureHead pictureHead(const Look &look, uint64_t at, uint64_t size);

} // namespace srpss_audio
