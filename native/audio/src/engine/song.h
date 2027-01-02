#pragma once

#include <atomic>
#include <cstdint>
#include <functional>
#include <memory>
#include <vector>

#include "../base/watch.h"
#include "../sound/night.h"
#include "../sound/voice.h"
#include "../track.h"

namespace srpss_audio {

// Opens the bytes of a track. Called on a deck's own thread, so a sleeping disk keeps nobody else waiting. The first one:
// once it is set, nobody waits for them any more.
using Opener = std::function<std::unique_ptr<Reader>(const std::atomic<bool> &, Reason &)>;

// A file as its listener knows it: one song, with its frames counted from 0 at the rate it begins with. Nearly every file
// is one piece of sound. Where one goes on at another rate, with other channels or with another recording, each such part
// is opened as a track with a deck of its own, and the row joins them as it joins songs. This is the list of the parts,
// each named by its place in the file. It grows as they are found; every thread may ask.
class Song {
public:
    Song(uint64_t id, Opener opener);

    uint64_t id() const { return id_; }
    // Opens one of its parts. When reading.stop is set, what came of it is to be thrown away.
    std::unique_ptr<Track> open(uint64_t part, const Reading &reading, Reason &reason, TagListener *also = nullptr, bool mayGuess = false) const;

    // What somebody has measured of it: for the picture as soon as it is known, for the ear only as long as nothing of the
    // song has been heard. From then on its gain stays what it is. These are the engine's control thread's alone.
    Loudness measured {}, heeded {};
    NightSong night {}; // goes over to what is known now, too
    std::shared_ptr<const VoiceLine> voice {}; // is gone over to in a few seconds. Null: nobody has measured it
    bool begun = false; // something of it has been heard

    // What the track that plays a part knows by now. True: that is news.
    bool learn(uint64_t part, const Track &track);
    // This part cannot be played, so the song ends before it, and that is why.
    void lose(uint64_t part, Reason reason);
    // One part of it is over, but not the song: if that part has broken off, the song's end will tell.
    void note(Reason reason);
    // Work for a quiet moment: looks at a part that has not been opened yet, so that the whole length is known early. True:
    // there was one. `stop` as for open(): whoever stops it has found out nothing.
    bool explore(const std::atomic<bool> &stop);

    CodecId codec();
    bool narrow();        // how wide its sounds are is not played, at least in one of its parts so far
    Format format();      // these two as the song begins. Rate 0: nobody has looked at it yet
    int64_t frames();     // of all of it, -1: unknown until its end
    Reason trouble();     // of its parts so far
    std::vector<Gap> gaps();

    uint64_t after(uint64_t part);       // the part that follows, 0: none
    uint64_t partAt(int64_t frame);      // the last one that begins there or before
    int64_t toSong(uint64_t part, int64_t frame); // from a part's own frame to the song's, and back
    int64_t toPart(uint64_t part, int64_t frame);

private:
    struct Part {
        uint64_t place = 0;
        Format format {};    // rate 0: nobody has looked at it yet
        int64_t frames = -1; // its own
        int64_t begins = -1; // the song's frame its first one falls on. -1: not known, because of a part before it
        std::vector<Gap> gaps {};
    };
    size_t indexOf(uint64_t part) const;
    void count();

    const uint64_t id_;
    const Opener opener_;

    Mutex mutex_; // guards what follows
    std::vector<Part> parts_; // in their order
    CodecId codec_ = CodecId::Pcm;
    bool narrow_ = false;
    int64_t frames_ = -1;
    uint64_t limit_ = ~uint64_t(0); // from this place on nothing is played
    Reason trouble_;
    bool exploring_ = false;
};

} // namespace srpss_audio
