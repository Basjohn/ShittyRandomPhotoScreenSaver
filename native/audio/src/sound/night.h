#pragma once

#include <cstdint>
#include <memory>
#include <vector>

#include "../base/format.h"
#include "weighing.h"

namespace srpss_audio {

// Night Mode, for listening at low volume: inside a song the loud places are turned down and the quiet ones up, each half
// the way to how loud the song is as a whole. So a song's range of loudness is halved and the song stays about as loud as
// it was. It works like a slow hand at the volume: the loudness is the ear's, of the last seconds, there is one gain for
// all channels, and it goes up by about one decibel a second at most. Only when it suddenly gets loud it goes down at once,
// and a moment before. What is nearly silent is lifted less and silence not at all, so that a song still ends and nobody
// hears its hiss.
//
// This is what never changes of it, for one stream.
class Night {
public:
    explicit Night(const Format &stream);

    const Format stream;

    int64_t step() const { return step_; } // the sound is heard in pieces of so many frames, from the first one on
    int64_t steps() const { return glides_; } // so many of them have a say in one gain
    int64_t ahead() const { return (glides_ + 1) * step_; } // so many frames behind the one that comes out it must know
    int64_t warmth() const { return stream.rate; } // and so many before a place where nobody has listened yet
    size_t remembers() const { return ear_.remembers() + ear_.squares() + 5; } // numbers. All zero: nothing was heard

    // The next step. `whole`: how loud the song it belongs to is as a whole, in LUFS. Gives the dB that they ask for.
    double hear(double *remembered, const double *frames, double whole) const;

private:
    friend class NightLevels;

    const int64_t step_;
    const Weighing ear_;
    const double slow_, quick_, rests_, tires_; // what is left after a step: of the two loudnesses, and in silence
    const double wakes_, turns_, most_;         // so much changes in a step
    const int64_t glides_, pause_;              // steps
};

// What every frame of a row of songs is multiplied by for it. The gain is known at the first frame of every step, and goes
// on a straight line from there to the next. One that was given stays: when the sound behind it becomes another one, or Night
// Mode is switched, the next ones go on from it.
class NightLevels {
public:
    // The row begins, and `night` with it. `kept`: so many of its frames can still be asked for. Null: nothing is changed.
    void begin(std::shared_ptr<const Night> night, int64_t kept);
    // From the frame `place` on this one is wanted, or none. Only what lies before `held` is still the sound that was heard.
    void back(const std::shared_ptr<const Night> &night, int64_t place, int64_t held);

    int64_t ahead() const { return isAwake_ ? night_->ahead() : 0; }
    // To know what the frames before `until` are multiplied by it must hear the step() frames from heard() on.
    bool needs(int64_t until) const { return isAwake_ && until > 0 && given_ < (until - 1) / night_->step() + 1; }
    int64_t heard() const { return heard_; }
    int64_t step() const { return night_->step(); }
    void hear(const double *frames, double whole);

    void pass(double *frames, uint32_t channels, int64_t count, int64_t place) const; // `place`: of the first one
    bool changes(int64_t place) const; // whether that frame is made louder or quieter

private:
    // The gain at the first frame of a step.
    struct Knot {
        double gain = 0.0;  // dB
        double share = 0.0; // of it: less than all of it while Night Mode comes or goes
        double level = 1.0;
    };

    Knot &knot(int64_t which) { return knots_[size_t(which) % knots_.size()]; }
    double level(int64_t which) const { return which > given_ ? 1.0 : knots_[size_t(which) % knots_.size()].level; }
    double *noted(int64_t place);
    void prepare();
    void give();

    std::shared_ptr<const Night> night_; // the last one that was wanted
    int64_t kept_ = 0;
    bool isWanted_ = false, isAwake_ = false;
    int64_t heard_ = 0;  // frames
    int64_t given_ = -1; // the last step whose gain is settled
    std::vector<double> memory_, notes_; // what is remembered, and what it was at every kNoted-th frame
    std::vector<double> asked_;          // the dB that each step asks for
    std::vector<Knot> knots_;
};

} // namespace srpss_audio
