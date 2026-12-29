#pragma once

#include <memory>
#include <vector>

#include "../sound/equalizer.h"
#include "../sound/lift.h"
#include "../sound/limiter.h"
#include "../sound/night.h"
#include "../sound/staging.h"
#include "reel.h"

namespace srpss_audio {

// What the user wants to be done to the joined tracks, worked out for one stream. Null: nothing is changed there.
struct Treatment {
    std::shared_ptr<const Equalizer> equalizer {};
    std::shared_ptr<const Staging> staging {}; // for the speakers
    // The device is ours alone and the volume is full. So where nothing else has changed a song's numbers, they come out as they
    // are in its file, also if the sound passes full scale between two of them: that is what such a device was asked for.
    bool exact = false;
    std::shared_ptr<const Lift> lift {}; // of every song whose cue has a voice

    bool operator==(const Treatment &) const = default;
};

// What the joined tracks go through as one signal before they are finished: a reel, behind it the lift of the voice, for the
// ear alone, then the equalizer, then what is done for the speakers, then Night Mode, if there is anything of these, and behind that the limiter. They remember what was
// before, and the speakers and the limiter look at what comes. So the reel's sound is kept, and what they remembered on the
// way: after a step back the same frames come out as the same numbers. Another treatment first hears, and nobody else does,
// the last second before the place where it takes over: from there on it is as if it had always been so. Only Night Mode
// comes and goes within a second, because it changes how loud the music is. The frames are the reel's, each in its place:
// looking ahead moves nothing. Used by the mixer's thread alone.
//
// Night Mode is planned for every song before it is heard (NightPlan), and its plans come with the row. So it hears nothing,
// and the wishes for the equalizer and the speakers change nothing for it.
class Finish {
public:
    // `ahead`: how many frames the mixer may be ahead of a place that it goes back to.
    Finish(const Format &stream, int64_t ahead);

    // Another reel: the first track of the row from its frame `frame` on, treated like this.
    void begin(std::vector<Cue> row, int64_t frame, Treatment treatment = {});
    int64_t begins() const { return reel_->begins(); } // where in the reel that frame lies
    Reel::Name first() const { return reel_->nameOf(begins()); } // and what it is

    // Frames of one track that are done, and which they are. No frames: nothing has come yet, or it is over.
    struct Piece {
        int64_t frames = 0;
        int64_t place = 0;   // of the first one in the reel
        Reel::Name name {};  // and what it is
        int64_t limited = 0; // of them the limiter has changed
        double quieter = 1.0; // what all of them were divided by for the speakers
    };
    // For each a Take::depth(), and what the Visualizers see: the song as it is meant, behind the equalizer and before all that
    // is done for the speakers, whatever they are and however far the stage for them looks ahead. Every song has its own
    // level there and not the ear's (Seen).
    Piece mix(double *to, uint8_t *depths, float *seen, int64_t wanted);
    bool enough(int64_t wanted); // that many frames are there, or all that will come of the track that is read
    bool over() const { return reel_->over() && place_ >= held_; }
    int64_t left() { return reel_->left(); }     // both as the reel says
    size_t holds() const { return reel_->holds(); }

    // Another row or another treatment. The row begins with a track of the old one that is heard now. True: it changes what
    // has come out already, and back() has to follow. Otherwise it is simply gone on with.
    bool change(std::vector<Cue> row, Treatment treatment = {});
    // Lets a new treatment hear all that it must have heard at this place. It is the long part of what back() does, and may
    // be done before it is known where that will go, which is behind this place.
    void warm(int64_t place);
    // The next frame is this one again, no further back than the mixer was ahead.
    void back(int64_t place);

private:
    int64_t staged() const { return treatment_.staging ? treatment_.staging->ahead() : 0; }
    int64_t lifted() const { return treatment_.lift ? treatment_.lift->ahead() : 0; }
    int64_t looks() const { return limiter_.ahead() + staged() + lifted(); }
    int64_t known() const { return reel_->over() ? held_ : held_ - lifted(); } // so far all is there that a frame hangs on
    int64_t warmth() const;
    void start(int64_t place);
    double *noted(int64_t place);
    void pull(int64_t until);
    void copy(double *to, int64_t place, int64_t count) const;
    void raise(int64_t until);
    int64_t feed(int64_t most, bool first); // first: not once more
    void curve(int64_t at, int64_t count);
    // Whether the equalizer or the speakers change anything.
    bool rings() const { return treatment_.equalizer || (treatment_.staging && !treatment_.staging->copies()); }
    // Whether anything before the limiter has changed this frame's numbers. The one place that says so: for the limiter, and
    // through the take's depths for the render thread, which tells whoever shows it (pure).
    bool altered(int64_t place) const
    {
        return rings() || night_.changes(place) || lifts_[size_t((place + room_) % room_)]
            || depths_[size_t((place + room_) % room_)] == kAltered;
    }
    size_t ofCurves() const { return ofEqualizer_ > 0 ? 2 * ofEqualizer_ + 1 : 0; }

    const Format stream_;
    const int64_t room_; // frames of the reel's sound that are kept
    Limiter limiter_;
    std::unique_ptr<Reel> reel_;
    Treatment treatment_;
    std::unique_ptr<Stage> stage_; // null: nothing is done for the speakers
    std::vector<double> kept_; // the frame `place` lies at place % room_
    std::vector<float> seen_;  // and so does what comes out of the equalizer for it
    std::vector<double> shares_; // what that is multiplied by: a song's own, so the curve must not carry it into the next one
    std::vector<uint8_t> depths_, own_;
    std::vector<double> raised_; // what the voice's lift adds to every frame,
    std::vector<uint8_t> lifts_; // and whether it adds anything
    int64_t raisedTo_ = 0;       // up to here that is known
    Lift::Trail lifting_;
    std::vector<Limiter::Levels> levels_; // of what lay behind the limiter when that frame went in
    NightLevels night_;
    bool isNight_ = false;
    size_t ofEqualizer_ = 0;
    // What is remembered, and what it was at every kNoted-th frame: by the equalizer for the ear, by the same one for the
    // Visualizers, for how many frames that still counts, and by the stage.
    std::vector<double> memory_, notes_;
    int64_t held_ = 0;             // so many frames have come out of the reel
    int64_t fed_ = 0;              // and gone on towards the limiter
    int64_t place_ = 0;            // the next one that comes out of it
    bool anew_ = false;            // the reel has another row, and has not gone back yet
    bool cold_ = false;            // the treatment is another one, and nothing has gone through it yet
    bool turns_ = false;           // Night Mode was switched, and has not gone back yet
    std::vector<double> work_;     // frames under way
    std::vector<double> shown_;    // and for the Visualizers
    std::vector<double> hop_;      // of the lift
    std::vector<uint8_t> changed_, exact_;
};

} // namespace srpss_audio
