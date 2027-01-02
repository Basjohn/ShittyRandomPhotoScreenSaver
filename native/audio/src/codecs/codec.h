#pragma once

#include <cstdint>
#include <memory>
#include <vector>

#include "../base/format.h"
#include "../base/loudness.h"
#include "../base/reason.h"

namespace srpss_audio {

enum class CodecId : uint8_t { Pcm, Flac, Mp3, Opus, Vorbis, Alac, WavPack, Aac, Ape };

// One packet of packed sound, as a container hands it out.
struct Packet {
    std::vector<uint8_t> data;
    int64_t frame = 0;   // where its first frame lies in the coded sound; before 0: not part of the sound
    int64_t frames = 0;  // how many it must give, 0: only the codec knows
    bool fresh = false;   // the packet before it is missing: the codec starts anew
    bool guessed = false; // nobody can say how much is missing before it, so `frame` is only the next place
    bool cut = false;     // the file ends inside it, by what the file itself says
    // Its own checksum says that something in its first so many bytes is damaged. It gives no sound then, but the packets behind
    // it may lean on the rest. 0: nothing says so.
    uint32_t spoiled = 0;
};

// What a packet became: frames of the track's format, channels in Windows' order.
struct Block {
    std::vector<uint8_t> bytes;
    uint32_t frames = 0;
    bool hollow = false; // the packet leans on earlier ones that were not there: it gave less than its frames
    uint32_t behind = 0; // of a hollow one: so many frames behind it lean on what it did not give, and are not right either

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
    uint64_t packed = 0; // bytes that the sound takes in the file
    Reason missing;      // what the file does not have or what of it is not played, told once all of the above was
    Loudness loudness {}; // by its tags
    // Whoever opens the file is content with a length that is near enough, where the exact one takes reading it through. And
    // whether `frames` is such a one: only what is asked so is answered so, for what is played has to be exact.
    bool mayGuess = false, guessed = false;
    // Where in the file the song goes on with sound that needs another codec or another format: another rate, other channels,
    // another recording. `frames` ends there, and the rest is opened as a part of its own. 0: nowhere, as far as is known.
    uint64_t next = 0;
    // Frames of the longest packet, where packets stand on their own and are so long that unpacking one takes a while. The
    // track then keeps the last one for jumps, begins with the next one early, and does not end over a single lost one.
    int64_t longest = 0;
    // HE-AAC: the sound has twice the rate of its lower half, and some files count everything in that one's.
    bool doubled = false;
    // HE-AAC: frames by which its upper half makes all of the sound late. iTunes' way to tell an encoder's delay leaves them out.
    int64_t late = 0;
    // HE-AAC v2: the places of its sounds are played, their width is not.
    bool narrow = false;
};

// For a codec that must look at packets before it can say what they are: puts one behind the setup, its length in front.
inline void addPacket(std::vector<uint8_t> &setup, const std::vector<uint8_t> &packet)
{
    for (int shift = 24; shift >= 0; shift -= 8)
        setup.push_back(uint8_t(packet.size() >> shift));
    setup.insert(setup.end(), packet.begin(), packet.end());
}

// Turns packets into samples. It never sees a file, counts nothing and names no library in this header.
class Codec {
public:
    virtual ~Codec() = default;
    virtual Reason open(Contents &contents) = 0;
    virtual Reason decode(const Packet &packet, Block &block) = 0;
    // Forgets every packet so far, one that is only begun too: the next one comes from another place.
    virtual void reset() = 0;
    // For long packets: does a small part of what decode() will be asked for next, with this very packet and this very
    // block. False: there is nothing left to do before it.
    virtual bool prepare(const Packet &packet, Block &block)
    {
        (void)packet, (void)block;
        return false;
    }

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
    // Frames behind such a new beginning that may be softer than they should be.
    virtual int64_t soft() const { return runUp(); }
    // What of the sound was not played, though no packet was damaged. Told at the end.
    virtual Reason missing() const { return {}; }
};

std::unique_ptr<Codec> makeCodec(CodecId id);

} // namespace srpss_audio
