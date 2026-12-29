#pragma once

#include <cstddef>
#include <cstdint>

#include "../base/bytes.h"

namespace srpss_audio {

constexpr uint32_t kMostFreeBytes = 2304; // the longest frame the decoder takes; no usual one comes near it

// What stands in front of every frame of MPEG sound that lies in a file of its own: layer III, which is MP3, and AAC, whose
// way to do it is called ADTS.
struct MpegFrame {
    uint32_t bytes = 0;    // the whole frame's length. 0: free format, the header does not say it
    uint32_t samples = 0;  // of every channel
    uint32_t rate = 0;
    uint32_t channels = 0;
    uint32_t padding = 0;  // already in bytes
    uint32_t sideAt = 4;   // where the side information begins
    uint32_t mainAt = 0;   // where the packed sound begins
    bool free = false;
    bool mpeg1 = false;
    bool aac = false;

    // How many bytes before this frame its packed sound begins: the reservoir earlier frames have filled.
    uint32_t reachesBack(const uint8_t *frame) const
    {
        return aac ? 0 : mpeg1 ? uint32_t(be16(frame + sideAt)) >> 7 : frame[sideAt];
    }
};

constexpr size_t kMpegHeadBytes = 8; // enough for reachesBack()

inline bool readAacFrame(const uint8_t *p, MpegFrame &frame)
{
    static constexpr uint32_t kRates[] = { 96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350 };
    const uint32_t rateCode = (p[2] >> 2) & 15;
    if (p[0] != 0xFF || (p[1] & 0xF6) != 0xF0 || rateCode > 12)
        return false;
    frame = {};
    frame.aac = true;
    frame.bytes = (uint32_t(p[3] & 3) << 11) | (uint32_t(p[4]) << 3) | (p[5] >> 5);
    frame.samples = 1024 * ((p[6] & 3) + 1u); // up to four packets in one frame
    frame.rate = kRates[rateCode];
    frame.mainAt = (p[1] & 1) ? 7 : 9; // a checksum may stand between
    return frame.bytes > frame.mainAt;
}

inline bool readMpegFrame(const uint8_t *p, MpegFrame &frame)
{
    if ((p[1] & 6) == 0)
        return readAacFrame(p, frame);
    const uint32_t version = (p[1] >> 3) & 3, layer = (p[1] >> 1) & 3, rateCode = (p[2] >> 2) & 3, code = p[2] >> 4;
    if (p[0] != 0xFF || (p[1] & 0xE0) != 0xE0 || version == 1 || layer != 1 || rateCode == 3 || code == 15)
        return false;
    static constexpr uint32_t kRates[] = { 44100, 48000, 32000 };
    static constexpr uint16_t kFirst[] = { 0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320 };
    static constexpr uint16_t kSecond[] = { 0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160 };
    frame.aac = false;
    frame.mpeg1 = version == 3;
    frame.samples = frame.mpeg1 ? 1152 : 576;
    frame.rate = kRates[rateCode] >> (version == 3 ? 0 : version == 2 ? 1 : 2);
    frame.channels = (p[3] >> 6) == 3 ? 1 : 2;
    frame.padding = (p[2] >> 1) & 1;
    frame.free = code == 0;
    frame.bytes = frame.free ? 0
                             : frame.samples * (frame.mpeg1 ? kFirst : kSecond)[code] * 125 / frame.rate + frame.padding;
    frame.sideAt = (p[1] & 1) ? 4 : 6; // a checksum may stand between
    frame.mainAt = frame.sideAt + (frame.mpeg1 ? (frame.channels == 1 ? 17 : 32) : (frame.channels == 1 ? 9 : 17));
    return frame.free || frame.bytes > frame.mainAt;
}

// Whether the checksum of a layer III frame, of which `mainAt` bytes are here, is the one of what it stands for: the second half of the
// header and the side information, which say how the packed sound is to be read and how loud it is. The sound itself has none.
inline bool isSumRight(const uint8_t *p, const MpegFrame &frame)
{
    uint32_t sum = 0xFFFF;
    for (uint32_t i = 2; i < frame.mainAt; i = i == 3 ? frame.sideAt : i + 1) {
        sum ^= uint32_t(p[i]) << 8;
        for (int bit = 0; bit < 8; ++bit)
            sum = sum & 0x8000 ? (sum << 1) ^ 0x18005 : sum << 1;
    }
    return sum == be16(p + 4);
}

// Whether two headers belong to the same stream. AAC's also tell the profile, the channels and the packets in a frame.
inline bool sameMpegStream(const uint8_t *a, const uint8_t *b)
{
    if ((a[1] & 6) == 0)
        return ((a[1] ^ b[1]) & 0xFE) == 0 && ((a[2] ^ b[2]) & 0xFD) == 0 && ((a[3] ^ b[3]) & 0xC0) == 0 && ((a[6] ^ b[6]) & 3) == 0;
    return ((a[1] ^ b[1]) & 0xFE) == 0 && ((a[2] ^ b[2]) & 0x0C) == 0 && ((a[2] >> 4) == 0) == ((b[2] >> 4) == 0);
}

} // namespace srpss_audio
