#pragma once

#include <algorithm>
#include <memory>
#include <optional>
#include <vector>

#include "../sound/night.h"
#include "../sound/resampler.h"
#include "../sound/speakers.h"
#include "../sound/voice.h"
#include "deck.h"
#include "take.h"

namespace srpss_audio {

// How a track follows the one before it.
struct Join {
    enum class Kind : uint8_t {
        Gapless,  // its first frame comes behind the last one
        Fade,     // the one before fades out in its last seconds
        Crossfade // both together, at equal power
    };

    Kind kind = Kind::Gapless;
    double seconds = 0.0; // of a fade

    bool operator==(const Join &) const = default;
};

// A track for the Visualizers. They get every song at one level, whatever the ear is given.
struct Seen {
    double level = 1.0;               // what the map's numbers are multiplied by for them
    std::optional<float> loudness {}; // of the track itself, in LUFS, if anybody knows it

    bool operator==(const Seen &) const = default;
};

// One track of a row.
struct Cue {
    std::shared_ptr<Deck> deck;               // it is open
    std::shared_ptr<const RateFilter> filter; // from its rate to the stream's. Null: they are the same
    SpeakerMap map;                           // from its speakers to those of the stream that are there
    double level = 1.0;                       // what the map's numbers are multiplied by
    Join join {};                             // to the track before it
    Seen seen {};
    bool goesOn = false;                      // the music of the track before it goes on in it
    double since = 0.0;                       // so many seconds of its song lie before it
    std::shared_ptr<const NightPlan> night {}; // of its song. Null: there is no Night Mode
    std::shared_ptr<const VoiceLine> voice {}; // of its song, too. Null: the voice is not raised, or nobody has measured it
    double softer = 1.0;                      // while a voice is raised its level is multiplied by this, too
    bool lifts = false;                       // voices are to be raised, whether it has a line or not
    bool begun = false;                       // something of its song has been heard

    double gain() const { return (voice ? softer : 1.0) * level / map.quieter(); } // what is done to the song itself

    // For one stream: the filter follows from the deck, and so does whether the music goes on.
    bool liesAs(const Cue &other) const // but for its voice
    {
        return deck == other.deck && map == other.map && level == other.level && join == other.join;
    }
    bool soundsAs(const Cue &other) const
    {
        return liesAs(other) && voice == other.voice;
    }
    bool operator==(const Cue &other) const
    {
        return soundsAs(other) && seen == other.seen && goesOn == other.goesOn && since == other.since && lifts == other.lifts
            && (night == other.night || (night && other.night && *night == *other.night));
    }
};

// Tracks one behind the other as one signal at the stream's rate and for its speakers. Tracks of one rate that are joined
// without a gap run through one filter, so two halves of a song are the uncut song; where the stream has their rate their
// numbers pass untouched. Everything else is a strand of its own, and strands that overlap are added up. Where one track
// follows another without a gap, the one with more gain gives way, the first in its last 30 ms or the second in its first 5:
// no frame ever gets more than its own song has. Its own frames count from 0. Used by the mixer's thread alone.
class Reel {
public:
    // The first track of the row from its frame `frame` on, then the others. In front of that frame come `before` more of the
    // reel's own, or as many as the track has there.
    Reel(std::vector<Cue> row, int64_t frame, const Format &stream, int64_t before = 0);
    int64_t begins() const { return begins_; } // where that frame lies

    // What came out: frames with one Take::depth(). No frames: nothing has come yet, or it is over.
    struct Piece {
        int64_t frames = 0;
        uint8_t depth = kAltered;
        bool own = false; // some of it has sound for more than the front pair
    };
    // `shares`: what each frame is to be multiplied by, so that the Visualizers have every song at its Seen::level. One
    // number for a song, and where it gives way for the ear it does so for them, by their levels.
    Piece mix(double *to, double *shares, int64_t wanted);
    // What is heard at a place, up to a second behind the next frame: the song, its frame, and its rate, up to another place.
    struct Name {
        uint64_t track = 0;
        int64_t frame = 0;
        uint32_t rate = 0;
        int64_t until = kNever;
        uint64_t deck = 0;
        Seen seen {};
        double quieter = 1.0; // what its map has divided by
    };
    Name nameOf(int64_t place) const;
    // What Night Mode does there, up to as far back.
    NightAim night(int64_t place) const;
    // How the leading voice of the song that is heard there sings, for whoever raises it.
    VoiceLine::Aim voice(int64_t place) const;
    bool enough(int64_t wanted); // that many frames are there, or all that will come of the track that is read
    bool over() const;           // everything has come out
    int64_t left();              // frames until the last track of the row ends, -1: nobody knows
    size_t holds() const;        // so many tracks have begun and may be gone back to

    // Another row. It begins with a track of the old one that is heard now. True: it changes what has come out already, and
    // back() has to follow. Otherwise it is simply gone on with. For another Seen alone nothing is mixed again: the next
    // frames go over to it. What Night Mode does is not in the reel's sound, so another plan is only noted. And another line
    // of a song that is heard is gone over to from the next frames on, in a few seconds: it has only been measured by now.
    // Where somebody switches the voice's lift itself, that is mixed again and is there at once.
    bool change(std::vector<Cue> row);
    // The next frame is this one again, at most a second back, and from there on it is as the newest row says.
    void back(int64_t place);

private:
    static constexpr int64_t kLongAgo = -kNever / 2;
    static constexpr size_t kVoices = 8;

    // From a frame of the strand on a part goes over to another line, or to none. It was this one before, and what it goes to
    // is the next one's, or its cue's.
    struct Turn {
        int64_t from = 0;
        std::shared_ptr<const VoiceLine> was {};
    };
    struct Part {
        Cue cue;
        int64_t first = 0; // the strand's frame, at the track's rate, that the track's frame `from` falls on
        int64_t from = 0;
        int64_t named = 0; // from this frame of the reel on it is the one that is heard
        int64_t turns = kLongAgo; // from this frame on it goes over to its cue's Seen, from what that `was` before
        Seen was {};
        std::vector<Turn> lines {}; // one behind the other. None: its cue's has always been its line
    };
    // Which lines count at a frame of the strand, and how far it has gone from the first to the second.
    struct Lines {
        const VoiceLine *was = nullptr, *now = nullptr;
        double over = 1.0;
    };
    struct Strand {
        std::shared_ptr<const RateFilter> filter;
        std::unique_ptr<Resampler> resampler; // null: its numbers pass as they are
        std::vector<Part> parts;
        bool joined = false;      // its first track follows the last one of the strand before it without a gap
        int64_t begins = 0;       // the reel's frame that its frame 0 falls on
        int64_t shift = 0;        // or this many up()ths of a frame before it
        size_t part = 0;          // which is read
        int64_t read = 0;         // the next frame that is read
        int64_t ends = -1;        // where the last part has ended
        int64_t rings = 0;        // frames of silence behind that which the filter still has something to say about
        int64_t closes = kNever;  // the reel's frame from which on there is nothing more
        int64_t riseAt = 0, rise = 0, fallAt = 0, fall = 0; // fades, in the reel's frames

        int64_t up() const { return filter ? filter->up : 1; }
        int64_t down() const { return filter ? filter->down : 1; }
        // Where in it the reel's frame `place` lies, in up()ths of a frame.
        int64_t steps(int64_t place) const { return std::max<int64_t>(place - begins, 0) * down() + shift; }
        double frame(int64_t place) const { return double(steps(place)) / double(up()); }
        int64_t lowest() const { return parts.front().first - parts.front().from; } // before it there is only silence
        bool empty() const { return ends >= 0 && (!resampler || (resampler->finished() && resampler->ready() == 0)); }
        double level(int64_t place) const;
        size_t heard(int64_t place) const; // which part
    };
    // The tracks that one is joined to without a gap. Null: there is none. One that is not read yet is only a Cue.
    struct Neighbours {
        const Part *before = nullptr, *next = nullptr;
        const Cue *behind = nullptr;
    };
    // How a track gives way at its joins: what is left there of its own gain, and 1 everywhere else.
    struct Yield {
        double before = 1.0, behind = 1.0; // the gain of its neighbours against its own: only less than 1 matters
        int64_t rise = 0, fall = 0;        // its first and last frames, in which it goes from the one and to the other

        double at(double since, double left) const; // so many frames behind its beginning and before its end
    };
    // Where the next track comes in.
    struct Meeting {
        int64_t due = kNever; // from here on it matters
        int64_t end = 0;      // the reel's first frame at or behind the last track's end
        int64_t nearest = 0;  // and the one nearest to it
    };

    bool chains() const;
    Meeting meeting();
    void meet();
    void start(const Meeting &now);
    void settle(Strand &strand);
    bool goOn(Strand &strand);
    int64_t endOf(const Strand &strand) const;
    int64_t placeOf(const Strand &strand, int64_t frame) const;
    int64_t nearestOf(const Strand &strand, int64_t frame) const;
    Neighbours neighbours(const Strand &strand, size_t part) const;
    static Yield yields(const Part &part, double before, double behind);
    Yield yields(const Strand &strand, size_t which, int64_t end) const;
    static int64_t glideOf(const Part &part);
    static Lines linesAt(const Part &part, double frame);
    static double levelAt(const Part &part, double frame);
    static bool glides(const Part &part, double from, double to);
    static bool isGentle(const Strand &strand, const Part &part, const Cue &cue);
    static bool switches(const Strand &strand, const Part &part, const Cue &cue);
    static void learn(const Strand &strand, Part &part, const Cue &cue, int64_t frame);
    static void inherit(const Part &before, int64_t end, Part &part);
    int64_t alike(const Strand &strand, int64_t held, bool all, bool &own) const;
    double seenAt(const Part &part, int64_t place) const;
    size_t voices(int64_t place, const Strand *(&found)[kVoices]) const;
    void turn(Part &part, const Cue &cue);
    void share(double *to, int64_t count) const;
    int64_t ready(Strand &strand, int64_t wanted);
    int64_t take(Strand &strand, double *to, int64_t wanted);
    void give(Strand &strand, double *to, int64_t count);
    size_t rowOf(const Part &part) const;
    void prune();

    const uint32_t channels_, rate_; // of the stream
    std::vector<Cue> row_;           // the newest
    std::vector<Cue> next_;          // those of it that have not begun
    std::vector<Strand> strands_;    // in the order of their beginning. What is over stays for a second
    int64_t begins_ = 0;
    int64_t place_ = 0;              // the next frame
    int64_t until_ = kNever;         // the next one at which something begins
    std::vector<double> taken_, fed_, other_;
};

} // namespace srpss_audio
