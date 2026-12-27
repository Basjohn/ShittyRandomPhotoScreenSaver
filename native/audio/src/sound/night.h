#pragma once

#include <algorithm>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace srpss_audio {

// Night Mode, for listening at low volume: inside a song the loud places are turned down and the quiet ones up, each half
// the way to how loud the song is as a whole. So its range of loudness is halved and the song stays about as loud as it was.
// All of it is planned before the song is heard. The song is cut where it changes itself, into sections of eight seconds at
// least, and each of them gets one level. Inside a section nothing moves: a beat, a phrase and a fade stay as they were
// mixed. Between two of them the level goes over slowly, down before the loud one begins and up once the quiet one has
// begun. A place that would move for longer than it holds its level gets none of its own. What is nearly silent is lifted
// less and silence not at all, no section is lifted so far that the limiter would have to work, and a song that dies away
// does so at the level it has.
//
// This is that plan for one song. It hangs on the place in the song and on nothing else.
class NightPlan {
public:
    static constexpr double kPace = 3.0; // dB a second at most

    struct Section {
        double begins = 0.0;   // seconds into the song. The first one begins at 0, the last one has no end, and in each of
                               // them there is time for the ways over that lie in it
        double gain = 0.0;     // dB, 12 at most, up or down
        bool isSilent = false; // nobody hears it, so the gain comes to it and goes from it inside
    };
    explicit NightPlan(const std::vector<Section> &sections);

    struct Level {
        double gain = 0.0;  // dB
        double until = 1e9; // up to this second it stays so. Where it moves, that is the one that was asked for
    };
    Level at(double second) const;
    bool operator==(const NightPlan &) const = default;

private:
    struct Knot {
        double second, gain;

        bool operator==(const Knot &) const = default;
    };
    std::vector<Knot> knots_; // from each to the next one on a straight line
};

// What Night Mode knows of one song, and the plans it has made of that.
class NightSong {
public:
    // The song's loudness line (Meter::line). An empty one: nobody has measured it.
    void learn(std::vector<uint8_t> line);

    struct Wish {
        std::optional<double> own {};   // how loud the song is, in LUFS, if anybody knows. Of one with a line that tells it
        std::optional<double> album {}; // and its album, if the songs are to stay as unlike as they are
        std::optional<double> peak {};  // its highest value, in dB of full scale. Of one with a line that tells it, too
        double raised = 0.0;            // so many dB louder than in its file it comes to the limiter

        bool operator==(const Wish &) const = default;
    };
    // The same question gets the same plan. A song without a line has one level all the way.
    std::shared_ptr<const NightPlan> plan(const Wish &wish);

private:
    struct Made {
        Wish wish;
        std::shared_ptr<const NightPlan> plan;
    };

    std::vector<uint8_t> line_;
    std::vector<size_t> cuts_; // the half second with which each section begins. None: not cut yet
    std::vector<Made> made_;   // the last ones
};

// What Night Mode is to do at one place of a row of songs.
struct NightAim {
    double gain = 0.0;   // dB
    int64_t until = 0;   // up to this place it stays so
    int64_t begins = -1; // here the song has begun that is heard there,
    double pace = 0.0;   // and from the gain of the one before it goes over to its own by so many dB a second
    bool isHeard = true; // no: there is nothing any more, and the gain stays what it was
};

// What every frame of a row of songs is multiplied by. A gain that was given stays, and the next one never jumps: where Night
// Mode is switched, or where something else is to come than was known, it goes over from the one to the other.
class NightLevels {
public:
    // The row begins. `kept`: so many of its frames can still be asked for.
    void begin(uint32_t rate, int64_t kept);
    // What is aimed at has changed. `switched`: because Night Mode comes or goes. That takes a second at most, and everything
    // else goes over at the pace of a plan.
    void change(bool switched);
    void back(int64_t place); // from this place on the gains are given anew

    // The frames from `place` on. `aim` says for any place what is to be done there.
    template <typename Aim>
    void pass(double *frames, uint32_t channels, int64_t count, int64_t place, const Aim &aim)
    {
        while (given_ < place + count)
            give(place + count, aim(given_));
        multiply(frames, channels, count, place);
    }
    bool changes(int64_t place) const { return levels_[size_t(place) % levels_.size()] != 1.0; } // whether it does that frame

private:
    // From here on the gain goes over from what it was.
    struct Turn {
        int64_t place = 0;
        double from = 0.0; // dB
        double pace = 0.0; // dB a frame
    };

    void give(int64_t until, const NightAim &aim);
    double held(double gain) const;
    void multiply(double *frames, uint32_t channels, int64_t count, int64_t place) const;

    double rate_ = 0.0;
    std::vector<double> levels_; // of the frames before given_, each at its place % size
    int64_t given_ = 0;
    std::vector<Turn> turns_;    // the last one counts. Those before it do again after a step back
    bool isChanged_ = false, isSwitched_ = false;
};

} // namespace srpss_audio
