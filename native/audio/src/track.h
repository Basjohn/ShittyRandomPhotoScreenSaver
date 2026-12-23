#pragma once

#include <memory>

#include "codecs/codec.h"
#include "containers/container.h"
#include "io/reader.h"

namespace srpss_audio {

// One opened track: frames of its finished sound, counted from 0. This is the only place that counts frames: it drops
// what an encoder put in front and behind and what a jump unpacks only as a run-up, so read() always continues exactly
// and seek() gives exactly the frame it was asked for. Used by one thread at a time.
class Track {
public:
    static std::unique_ptr<Track> open(std::unique_ptr<Reader> reader, Reason &reason);

    const Format &format() const { return contents_.format; }
    CodecId codec() const { return contents_.codec; }
    int64_t frames() const { return contents_.frames; } // -1: unknown until the end
    int64_t position() const { return position_; }

    // Up to `wanted` frames in format(). Fewer: the track has ended, ending() says how.
    size_t read(void *to, size_t wanted);
    void seek(int64_t frame);

    bool ended() const { return ended_; }
    const Reason &ending() const { return ending_; } // not failed(): it was played to its end
    uint32_t gaps() const { return gaps_; } // how often a format that carries on had to carry on over something missing

    // Reads one more piece of the file into memory. False: enough is there.
    bool readAhead();

private:
    explicit Track(std::unique_ptr<Reader> reader) : reader_(std::move(reader)) { }
    bool advance();
    bool end(Reason reason);

    std::unique_ptr<Reader> reader_;
    std::unique_ptr<Container> container_;
    std::unique_ptr<Codec> codec_;
    Contents contents_;
    Packet packet_;
    Block block_;
    uint32_t blockAt_ = 0, blockEnd_ = 0;
    int64_t position_ = 0;
    int64_t reached_ = -1; // where the sound unpacked last ends
    uint32_t gaps_ = 0;
    bool ended_ = false;
    Reason ending_;
};

} // namespace srpss_audio
