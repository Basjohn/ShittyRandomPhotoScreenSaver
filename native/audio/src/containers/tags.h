#pragma once

#include <cstdint>
#include <functional>
#include <string_view>

#include "../base/loudness.h"
#include "../io/reader.h"

namespace srpss_audio {

// n bytes at a place, valid until the next call. Null: they are not there.
using Look = std::function<const uint8_t *(uint64_t at, size_t n)>;

// What the tags of a file say about its loudness, gathered while they are read. Everything else in them is stepped over. A
// damaged tag says nothing: it is never a reason not to play.
class LoudnessNotes {
public:
    // One note of a tag that has names: ReplayGain's, Opus' and Apple's Sound Check, in any case.
    void note(std::string_view name, std::string_view text);
    Loudness found() const;

    Loudness said; // by whatever is no such note

private:
    Loudness named_;
    double reference_ = 0.0; // dB by which the file's own reference is off from the usual one
};

// Vorbis' comments, as FLAC, Opus and Vorbis have them, in [at, end). `found` gets each short one, "NAME=text".
void eachComment(const Look &look, uint64_t at, uint64_t end, const std::function<void(std::string_view)> &found);
void readComments(const Look &look, uint64_t at, uint64_t end, LoudnessNotes &notes);

// An APE tag that ends at `end`. Gives its size, 0: there is none.
uint64_t readApeTag(Window &file, uint64_t end, LoudnessNotes &notes);

// The size of the tag that ends at `end`, of whatever kind, in a file whose sound begins behind `begin`. 0: there is none.
// How long it is stands at its end. That is only believed if a tag begins there: a damaged number would take some of the
// sound with it.
uint64_t lastTag(Window &file, uint64_t begin, uint64_t end);

// The size of the ID3 tag that begins with these ten bytes, and what is in it.
uint64_t id3Size(const uint8_t *head);
void readId3Tag(Window &file, uint64_t at, LoudnessNotes &notes);

} // namespace srpss_audio
