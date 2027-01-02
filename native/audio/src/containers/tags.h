#pragma once

#include <algorithm>
#include <cstdint>
#include <functional>
#include <initializer_list>
#include <string>
#include <string_view>
#include <vector>

#include "../base/loudness.h"
#include "../io/reader.h"

namespace srpss_audio {

// n bytes at a place, valid until the next call. Null: they are not there.
using Look = std::function<const uint8_t *(uint64_t at, size_t n)>;

// Every tag gives its notes names of its own. Id3: of its frames (TIT2), and of what TXXX and COMM call themselves. Id3Last:
// version 1, at the end of a file, with TITLE and the like. Ape and Comments: words. Items: MP4's (©nam). Chunks: RIFF's (INAM)
// and AIFF's (NAME).
enum class TagKind : uint8_t { Id3, Id3Last, Ape, Comments, Items, Chunks };

constexpr uint64_t kMostPicture = 32u << 20; // bytes

// A picture in a tag, and where it lies. `look` holds only as long as the call that brings it.
struct TagPicture {
    const Look &look;
    uint64_t at = 0, size = 0;
    uint32_t shows = 0; // as ID3 and FLAC count it: 3 the front cover, 1 and 2 a small sign for the file, 0 nobody says
};

// Somebody who wants to know something of what a file's tags say. Every kind of tag is walked in one way, whoever listens, and
// a note that nobody wants is not read: of that one nothing but its name and its length. A damaged tag says nothing. It is never a
// reason not to play.
class TagListener {
public:
    virtual ~TagListener() = default;
    // The notes that follow stand together in a tag of this kind.
    virtual void begin(TagKind kind) = 0;
    // Whether a note of this name and of at most so many letters is wanted. No name: that can only be told by reading it.
    virtual bool wants(std::string_view name, uint64_t letters) const = 0;
    // What it says: as UTF-8 where the tag names a coding, else as it stands there. Where one note says several things a zero
    // stands between them. Others listen too, so it may be unwanted.
    virtual void note(std::string_view name, std::string_view text) = 0;
    virtual bool wantsPictures() const { return false; }
    virtual void picture(const TagPicture &picture) { (void)picture; }
};

// All who listen. Null: nobody.
class TagListeners {
public:
    TagListeners(std::initializer_list<TagListener *> all)
    {
        for (TagListener *one : all)
            if (one)
                all_.push_back(one);
    }
    void begin(TagKind kind) const
    {
        for (TagListener *one : all_)
            one->begin(kind);
    }
    bool wants(std::string_view name, uint64_t letters) const
    {
        return std::any_of(all_.begin(), all_.end(), [&](const TagListener *one) { return one->wants(name, letters); });
    }
    void note(std::string_view name, std::string_view text) const
    {
        for (TagListener *one : all_)
            one->note(name, text);
    }
    bool wantsPictures() const
    {
        return std::any_of(all_.begin(), all_.end(), [](const TagListener *one) { return one->wantsPictures(); });
    }
    void picture(const TagPicture &picture) const
    {
        if (picture.size > 0 && picture.size <= kMostPicture)
            for (TagListener *one : all_)
                if (one->wantsPictures())
                    one->picture(picture);
    }

private:
    std::vector<TagListener *> all_;
};

// What the tags of a file say about its loudness.
class LoudnessNotes final : public TagListener {
public:
    void begin(TagKind kind) override { kind_ = kind; }
    bool wants(std::string_view name, uint64_t letters) const override;
    // ReplayGain's, Opus' and Apple's Sound Check, in any case, and ID3's frame for a player's volume.
    void note(std::string_view name, std::string_view text) override;
    Loudness found() const;

    Loudness said; // by whatever is no such note

private:
    TagKind kind_ = TagKind::Comments;
    Loudness named_;
    double reference_ = 0.0; // dB by which the file's own reference is off from the usual one
};

// Bytes that lie in memory, which have to stay there.
inline Look lookInto(const std::vector<uint8_t> &bytes)
{
    return [&bytes](uint64_t at, size_t n) { return at <= bytes.size() && n <= bytes.size() - size_t(at) ? bytes.data() + size_t(at) : nullptr; };
}

// The same of a part of a file. They are gone once nothing more of the file can be read: a tag of many MB may hold millions of
// notes, and whoever stops does not wait for them.
inline Look lookInto(const std::vector<uint8_t> &bytes, const Reader &file)
{
    return [inside = lookInto(bytes), &file](uint64_t at, size_t n) { return file.failed() ? nullptr : inside(at, n); };
}

// Vorbis' comments, as FLAC, Opus and Vorbis have them, in [at, end).
void readComments(const Look &look, uint64_t at, uint64_t end, const TagListeners &who);
// Where they end, by the lengths that stand in front of each of them, without a look at what they say. 0: nobody can tell.
uint64_t endOfComments(const Look &look, uint64_t at, uint64_t end);
// A picture as FLAC keeps it, in a block of its own.
void readPictureBlock(const Look &look, uint64_t at, uint64_t end, const TagListeners &who);

// An APE tag that ends at `end`. Gives its size, 0: there is none.
uint64_t readApeTag(Window &file, uint64_t end, const TagListeners &who);

// The size of the tag that ends at `end`, of whatever kind, in a file whose sound begins behind `begin`. 0: there is none.
// How long it is stands at its end. That is only believed if a tag begins there: a damaged number would take some of the
// sound with it.
uint64_t lastTag(Window &file, uint64_t begin, uint64_t end);

// The size of the ID3 tag that begins with these ten bytes, and what is in it.
uint64_t id3Size(const uint8_t *head);
void readId3Tag(Window &file, uint64_t at, const TagListeners &who);
// Version 1: the 128 bytes in front of `end`. False: there is none.
bool readId3Last(Window &file, uint64_t end, const TagListeners &who);

// The notes in a RIFF file's list, whose contents are [at, end).
void readInfo(Window &file, uint64_t at, uint64_t end, const TagListeners &who);

// Whether two names are the same but for large and small letters.
bool alike(std::string_view one, std::string_view other);

// One letter more, as UTF-8.
void addLetter(std::string &text, uint32_t letter);
// How many bytes the UTF-8 letter at `at` has. 0: there is no good one. `isCut`: the text ends inside it.
size_t letterAt(std::string_view text, size_t at, bool &isCut);
// Text that a tag calls UTF-8, with a mark (U+FFFD) for what is none in it.
std::string mended(std::string_view text);
// Letters of 16 bits as UTF-8, up to a zero or to the end of `n` bytes, which is then how many were taken. `big`: the higher
// half comes first. A mark in front of the letters may say otherwise, and that holds for whatever follows them, too.
std::string narrowed(const uint8_t *p, size_t &n, bool &big);

} // namespace srpss_audio
