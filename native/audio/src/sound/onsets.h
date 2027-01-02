#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <vector>

#include "../base/format.h"

namespace srpss_audio {

// What the search for a song's beats goes by (findBeats): when something new is heard, and which notes sound.
struct Onsets {
    static constexpr double kPerSecond = 200.0;
    static constexpr int kPerNotes = 4; // so many of them to one place of the notes

    // How much louder it gets in each place, on average over the frequencies of the bass, the middle and the highs.
    std::array<std::vector<float>, 3> jumps;
    // How loud each of the three is in each place, as it is: quiet sounds are not lifted here and nothing is compared. By it the
    // beats are judged that were found by the others.
    std::array<std::vector<float>, 3> loud;
    // How strongly each of the twelve notes sounds, in the bass and above it.
    using Notes = std::array<float, 12>;
    std::vector<Notes> bass, chords;
};

// Gathers that in one pass over a song. It keeps the last twelve seconds of what it heard and nothing before them.
class OnsetFinder {
public:
    OnsetFinder();
    ~OnsetFinder();

    // What comes now has this format and begins at this second of the song.
    void begin(const Format &format, double second);
    void feed(const double *frames, int64_t count);
    Onsets finish(); // nothing comes any more. Empty: the song is longer than any that is searched for beats

private:
    // Even bands: 3 up to 160 Hz, 28 up to 3 kHz and 47 up to 16 kHz.
    static constexpr std::array<size_t, 3> kBands { 3, 28, 47 };
    static constexpr size_t kAll = 3 + 28 + 47;
    static constexpr int64_t kAround = 1200; // places to either side that say how loud it is here
    static constexpr double kLongest = 3600.0; // seconds

    using Block = std::array<float, kAll>;
    class Ear; // for one rate

    void end();
    void look();
    void add(const Block &block, double power);
    void jump(int64_t of);

    std::unique_ptr<Ear> ear_;
    Format format_;
    int left_ = -1, right_ = -1, centre_ = -1; // of the channels
    double begins_ = 0.0;                      // seconds
    int64_t fed_ = 0;                          // frames since the format began
    std::vector<double> sound_, low_;          // from the frame `from_` on; and what is under 2 kHz of it, at a lower rate
    int64_t from_ = 0, lowFrom_ = 0;
    int64_t next_ = 0, nextNotes_ = 0;         // places

    std::vector<Block> blocks_; // from the place `first_` on
    std::vector<double> powers_;
    int64_t first_ = 0, jumped_ = 0;
    double around_ = 0.0;       // the powers around the next place that gets its jump
    int64_t counted_ = 0;
    std::array<Block, 3> levels_ {};
    bool long_ = false;
    Onsets out_;
};

} // namespace srpss_audio
