#pragma once

#include <memory>

#include "../codecs/codec.h"
#include "../io/reader.h"

namespace srpss_audio {

enum class Step : uint8_t { Packet, End, Failed };

// Reads the structure of a file and hands out its packets. All containers are ours: a stranger's file meets this code
// first, so every number in it is checked against the file before it is used.
class Container {
public:
    virtual ~Container() = default;
    virtual Reason open(Contents &contents) = 0;
    // For containers whose lengths only the codec can count. Called once, after the codec is open.
    virtual Reason measure(const Codec &codec, Contents &contents)
    {
        (void)codec, (void)contents;
        return {};
    }
    virtual Step next(Packet &packet, Reason &reason) = 0;
    // The next packet will be the last one from which `frame` of the coded sound still comes out right.
    virtual Reason seek(int64_t frame) = 0;
};

// The container of a file, found by its contents, never by its name.
std::unique_ptr<Container> openContainer(Reader &reader, Contents &contents, Reason &reason);

// One per kind of file. `start` is where it begins, behind any ID3 tag.
std::unique_ptr<Container> makeWavFile(Reader &reader);
std::unique_ptr<Container> makeAiffFile(Reader &reader);
std::unique_ptr<Container> makeFlacFile(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeOggFile(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeMp4File(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeWavPackFile(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeMp3File(Reader &reader, uint64_t start);

} // namespace srpss_audio
