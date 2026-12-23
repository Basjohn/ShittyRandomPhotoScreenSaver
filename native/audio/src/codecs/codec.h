#pragma once

#include <cstdint>
#include <memory>
#include <vector>

#include "../base/format.h"
#include "../base/reason.h"

namespace srpss_audio {

enum class CodecId : uint8_t { Pcm, Flac, Mp3, Opus, Vorbis, Alac, WavPack };

// One packet of packed sound, as a container hands it out.
struct Packet {
    std::vector<uint8_t> data;
    int64_t frame = 0;   // where its first frame lies in the coded sound; before 0: not part of the sound
    int64_t frames = 0;  // how many it must give, 0: only the codec knows
    bool runUp = false;  // needed only to bring the codec into its state: it may come out without sound
    bool gap = false;    // something was missing or in the way before it: the codec starts afresh, and it is counted
};

// What a packet became: frames of the track's format, channels in Windows' order.
struct Block {
    std::vector<uint8_t> bytes;
    uint32_t frames = 0;
    bool hollow = false; // the packet leaned on earlier ones that were not there, or is broken inside: it is silence

    template <typename T>
    T *room(uint32_t count, uint32_t channels)
    {
        bytes.resize(size_t(count) * channels * sizeof(T));
        frames = count;
        return reinterpret_cast<T *>(bytes.data());
    }
};

// What a container found out about a file. The codec may still correct the format.
struct Contents {
    CodecId codec = CodecId::Pcm;
    std::vector<uint8_t> setup; // what the codec needs before its first packet
    Format format;
    int64_t delay = 0;   // frames at the start of the coded sound that are not part of it
    int64_t frames = -1; // the finished sound's length, -1: unknown until its end
    Reason missing;      // what the file does not have or what of it is not played, told once all of the above was
};

// Turns packets into samples. It never sees a file, counts nothing and names no library in this header.
class Codec {
public:
    virtual ~Codec() = default;
    virtual Reason open(Contents &contents) = 0;
    virtual Reason decode(const Packet &packet, Block &block) = 0;
    // Forgets every packet so far: the next one comes from another place.
    virtual void reset() = 0;

    // How many frames `packet` gives after the packets before it, for containers that do not say it. `memory` belongs to
    // the caller, starts as 0 and carries what depends on the packet before. -1: this is no packet of this codec.
    virtual int64_t span(const uint8_t *packet, size_t n, int64_t &memory) const
    {
        (void)packet, (void)n, (void)memory;
        return -1;
    }
    // Whether a packet's span depends on the one before it.
    virtual bool linked() const { return false; }
    // Frames that must be unpacked before the first right one after a jump.
    virtual int64_t runUp() const { return 0; }
};

std::unique_ptr<Codec> makeCodec(CodecId id);

} // namespace srpss_audio
