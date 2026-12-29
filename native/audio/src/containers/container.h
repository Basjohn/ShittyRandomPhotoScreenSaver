#pragma once

#include <memory>

#include "../codecs/codec.h"
#include "../io/reader.h"

namespace srpss_audio {

class TagListener; // tags.h

// On the way to a place a file is halved until so few bytes are left, and read from there on. The files of the search that
// learns are small, and it is to find its way through the halving, too.
#ifdef SRPSS_AUDIO_SEARCH
constexpr uint64_t kReadThrough = 1024;
#else
constexpr uint64_t kReadThrough = 65536;
#endif

enum class Step : uint8_t { Packet, End, Failed };

// Behind a damaged place a song goes on if good sound comes again within this many seconds of its own time. Where a single
// packet is longer than that, the track allows one packet and a second.
constexpr int64_t kMostLost = 5;

// Reads the structure of a file and hands out its packets. All containers are ours: a stranger's file meets this code
// first, so every number in it is checked against the file before it is used.
class Container {
public:
    virtual ~Container() = default;
    // `also` hears, while this runs, what the file's tags say beside its loudness. Null: nobody wants to know.
    virtual Reason open(Contents &contents, TagListener *also) = 0;
    // For containers whose lengths only the codec can count. Called once, after the codec is open.
    virtual Reason measure(const Codec &codec, Contents &contents)
    {
        (void)codec, (void)contents;
        return {};
    }
    virtual Step next(Packet &packet, Reason &reason) = 0;
    // Once next() has said End: puts right what open() had said and the way to here has shown to be otherwise.
    virtual void correct(Contents &contents) { (void)contents; }
    // After next() has failed, or after the codec could make nothing of what it gave: goes to the next packet that looks
    // whole, at most `reach` bytes further on. False: there is none. Files with a table of their packets need nothing here.
    virtual bool skip(uint64_t reach)
    {
        (void)reach;
        return true;
    }
    // For containers that take the codec's setup from a packet: another one, when the codec found that one damaged.
    virtual bool another(Contents &contents)
    {
        (void)contents;
        return false;
    }
    // For whoever goes through all of the file anyway: whether the sum that the file keeps of all of itself speaks against what open() had
    // to believe. It may read the whole file, and only where there is a doubt.
    virtual Reason examine() { return {}; }
    // The next packet will be the last one from which `frame` of the coded sound still comes out right.
    virtual Reason seek(int64_t frame) = 0;
};

// The container of a file, found by its contents, never by its name. `part`: the place where a further part of the song
// begins, as Contents::next has said it. 0: the file from its beginning.
std::unique_ptr<Container> openContainer(Reader &reader, uint64_t part, Contents &contents, Reason &reason, TagListener *also = nullptr);

// One per kind of file. `start` is where it begins, behind any ID3 tag.
std::unique_ptr<Container> makeWavFile(Reader &reader);
std::unique_ptr<Container> makeAiffFile(Reader &reader);
std::unique_ptr<Container> makeFlacFile(Reader &reader, uint64_t start, uint64_t part);
std::unique_ptr<Container> makeOggFile(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeMp4File(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeWavPackFile(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeApeFile(Reader &reader, uint64_t start);
std::unique_ptr<Container> makeFrameFile(Reader &reader, uint64_t start);

} // namespace srpss_audio
