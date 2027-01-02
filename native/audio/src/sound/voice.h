#pragma once

#include <array>
#include <atomic>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

#include "../base/format.h"
#include "beats.h"
#include "fourier.h"
#include "onsets.h"

namespace srpss_audio {

class Alike;

// Where the leading voice of a song lies, from its beginning to its end: how high it sings, and how surely somebody does. It
// is found once, when the song is measured (VoiceFinder), so that nothing has to be guessed while the song is heard. It
// follows how high the voice is and never how loud anything is.
class VoiceLine {
public:
    static constexpr double kPerSecond = 50.0;

    // Two bytes for every place: the height, 1 to 228 in steps of a 72nd of an octave from kLowest on, and how sure it is, of
    // the phrase and not of the syllable: whoever goes by it must not waver with every one.
    explicit VoiceLine(std::vector<uint8_t> line) : line_(std::move(line)) { }

    struct Tone {
        double height = 0.0; // Hz
        double sure = 0.0;   // 0 to 1. 0: nobody sings, and there is no height
        bool known = false;  // there is a line at all
    };
    Tone at(double second) const; // between two places it goes from the one to the other, unless the voice leaps there

    // What is raised at a place. While a song goes over from one line to another one it is some of both.
    struct Aim {
        Tone was {}, now {};
        double over = 1.0; // so much of the way is behind it: 1 is all of it
        // How much of the whole lift there is: a song without a line has none.
        double amount() const { return (was.known ? 1.0 - over : 0.0) + (now.known ? over : 0.0); }
    };

    static constexpr double kLowest = 90.0; // Hz
    static double heightOf(double number);

private:
    std::vector<uint8_t> line_;
};

// Finds that line in one pass over a song. In every place it asks of each height that a voice can have how far its overtones
// stand out of what both sides of the sound share, once what the place has in common with the ones like it is taken out, and
// takes the way through all places on which they do so most and which leaps least. A singer keeps to a range: first it looks
// round the usual one, then round this song's own. It hears no words and knows no voices: where nobody sings it follows what
// leads instead.
class VoiceFinder {
public:
    // Once `stop` is set it ends soon, whatever it is at, and nobody may ask for what it found.
    explicit VoiceFinder(const std::atomic<bool> &stop);
    ~VoiceFinder();

    // What comes now has this format and begins at this second of the song.
    void begin(const Format &format, double second);
    void feed(const double *frames, int64_t count);
    // Nothing comes any more, and the song's beats are known. Now the line is too.
    void finish(const Onsets &onsets, const BeatMap &beats);
    std::vector<uint8_t> line() const;

private:
    class Ear; // for one rate

    void look();
    void end();
    void place(int64_t next);
    void hear(int64_t of);
    void decide(const Alike *alike);

    const std::atomic<bool> &stop_;
    std::unique_ptr<Ear> ear_;
    Format format_;
    int left_ = -1, right_ = -1, centre_ = -1; // of the channels
    double begins_ = 0.0;                      // seconds
    int64_t next_ = 0;    // the next place whose block is looked at
    int64_t scored_ = 0;  // and the next one that gets its scores
    int64_t fed_ = 0;     // frames since the format began
    std::vector<double> sound_; // left, right and centre in turn, from the frame `from_` on
    int64_t from_ = 0;

    // What was heard in every place that is still open: how strong each frequency is that may be the voice's. The one at 0, of
    // which there is none, says whether there is anything. A song of twelve minutes is open to its end; a longer one, and
    // one whose parts have other rates, is decided piece by piece, without the places that lie alike.
    std::vector<float> levels_;
    std::vector<uint8_t> heights_;
    std::vector<float> sure_;
};

} // namespace srpss_audio
