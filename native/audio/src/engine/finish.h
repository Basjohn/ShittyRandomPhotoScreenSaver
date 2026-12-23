#pragma once

#include <memory>
#include <vector>

#include "../sound/limiter.h"
#include "reel.h"

namespace srpss_audio {

// What the joined tracks go through as one signal before they are finished: a reel, and behind it the limiter. That one
// remembers what was before and looks at what comes. Both are kept, the reel's sound and what the limiter remembered at
// every frame of it: after a step back the same frames come out as the same numbers. The frames are the reel's, each in
// its place: looking ahead moves nothing. Used by the mixer's thread alone.
class Finish {
public:
    // `ahead`: how many frames the mixer may be ahead of a place that it goes back to.
    Finish(const Format &stream, int64_t ahead);

    // Another reel: the first track of the row from its frame `frame` on.
    void begin(std::vector<Cue> row, int64_t frame);

    // Frames of one track that are done, and which they are. No frames: nothing has come yet, or it is over.
    struct Piece {
        int64_t frames = 0;
        int64_t place = 0;   // of the first one in the reel
        Reel::Name name {};  // and what it is
        int64_t limited = 0; // of them the limiter has changed
    };
    Piece mix(double *to, uint8_t *depths, int64_t wanted); // a Take::depth() for each
    bool enough(int64_t wanted); // that many frames are there, or all that will come of the track that is read
    bool over() const { return reel_->over() && place_ == held_; }
    int64_t left() { return reel_->left(); }     // both as the reel says
    size_t holds() const { return reel_->holds(); }

    // Another row. It begins with a track of the old one that is heard now. True: it changes what has come out already, and
    // back() has to follow. Otherwise it is simply gone on with.
    bool change(std::vector<Cue> row);
    // The next frame is this one again, no further back than the mixer was ahead.
    void back(int64_t place);

private:
    void pull(int64_t until);
    int64_t feed(int64_t most, bool first); // first: not once more

    const Format stream_;
    const int64_t room_; // frames of the reel's sound that are kept
    Limiter limiter_;
    std::unique_ptr<Reel> reel_;
    std::vector<double> kept_; // the frame `place` lies at place % room_
    std::vector<uint8_t> depths_;
    std::vector<Limiter::Levels> levels_;
    int64_t held_ = 0;             // so many frames have come out of the reel
    int64_t fed_ = 0;              // and gone into the limiter
    int64_t place_ = 0;            // the next one that comes out of it
    bool anew_ = false;            // the reel has another row, and has not gone back yet
    std::vector<double> work_;     // frames under way
    std::vector<uint8_t> changed_;
};

} // namespace srpss_audio
