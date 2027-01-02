#pragma once

#include <atomic>
#include <optional>

#include "containers/song_notes.h"
#include "track.h"

namespace srpss_audio {

// The way in which a file is looked at. It rises when more is told of one, or something else: what a library has kept under a
// lower number is read again when there is time.
// 1: names, cover and sound. 2: its loudness, rating, mood, lyrics and MusicBrainz' numbers, and a length that may be guessed.
// 3: a guess that looks at more than one place, and ratings that carry a name or count in halves.
constexpr int kReadBy = 3;

// What a file says of itself, and what a look at its structure tells of its sound: enough for a library to list it. Nothing of
// it is unpacked but what opening it for playing takes.
struct Probed {
    SongTexts texts;
    std::optional<Cover> cover;
    Loudness loudness;     // by its tags
    int64_t frames = -1;   // as the player counts them, at the rate the song begins with. -1: that is known at its end only
    bool guessed = false;  // that is only about its length: to know it, the file would have to be read through
    uint64_t packed = 0;   // bytes that its sound takes
    CodecId codec = CodecId::Pcm;
    bool narrow = false;   // how wide its sounds are is not played
    Format format;         // rate 0: it cannot be played, and `trouble` says why
    Reason trouble;

    // Bits for a second of it, all of it together. 0: nobody knows.
    double bitRate() const { return frames > 0 ? double(packed) * 8.0 * format.rate / double(frames) : 0.0; }
};

// It opens the file as the player would, all its parts, on the thread that calls it, but reads none through for its length: that
// is guessed then. The bytes of the cover are only copied if
// they are wanted. Nothing: `stop` was set.
std::optional<Probed> probe(Reader &reader, bool wantsCover, const std::atomic<bool> &stop);

} // namespace srpss_audio
