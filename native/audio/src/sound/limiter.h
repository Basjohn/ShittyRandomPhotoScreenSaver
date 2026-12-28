#pragma once

#include <algorithm>
#include <cstdint>
#include <vector>

#include "true_peak.h"

namespace srpss_audio {

// Keeps every sample within full scale, and what lies between two of them: the last stage before the volume. It looks ahead.
// Where the sound would pass full scale, it becomes quieter around that in time, all channels alike, and comes back slowly
// behind it: nothing is cut off. A sound that stays within full scale goes through bit for bit.
class Limiter {
public:
    static constexpr int64_t kMostFed = TruePeak::kMostFed; // frames at once

    Limiter(uint32_t rate, uint32_t channels);

    // What it remembers of all the frames before: the levels it had come back to.
    struct Levels {
        double quick = 1.0, slow = 1.0;
    };

    // How many frames behind the one that comes out it must know.
    int64_t ahead() const { return ahead_; }
    // So many frames before a place must have gone in again before resume() there.
    int64_t remembers() const { return ahead_ + std::max<int64_t>(late_, 1); }
    void begin(); // nothing came before
    // `count` frames go in, and as many come out in their place: those that lie ahead() before them, at first silence.
    // `exact`, if there is any such, of each that goes in: its numbers are to come out as they are if no sample is too high.
    // What lies on either side of it is not looked at. `changed` says of each that comes out whether its numbers are other ones
    // now, `after`, if somebody wants to know, of each that goes in what is remembered behind it.
    void pass(double *frames, int64_t count, const uint8_t *exact, uint8_t *changed, Levels *after);
    // It has begun once more, and the last remembers() frames of an earlier time have gone in again. This is what it
    // remembered then: from here on it is as if it had never stopped.
    void resume(const Levels &then);

private:
    // The mean of the last levels, in whole numbers: it adds up nothing wrong however long it runs, and the mean of ones
    // is one.
    struct Mean {
        std::vector<int64_t> past;
        size_t at = 0;
        int64_t sum = 0;

        int64_t next(int64_t level);
    };
    // The level that a frame may have, by the highest value in it and behind it.
    struct Bound {
        int64_t frame = 0, level = 0;
    };

    int64_t least(int64_t level);
    int64_t levelOf(double highest);

    const uint32_t rate_, channels_;
    TruePeak between_;
    // Frames by which it learns later how high the sound goes between two samples than how high the samples are. They are a
    // part of ahead_: it has so much less time to turn down. At the lowest rates 5 ms are fewer frames than that: there it looks
    // twice as far ahead as the filter needs.
    const int64_t late_, ahead_;
    const double quickShare_, slowShare_, chargeShare_;
    std::vector<double> line_;   // the frames that have not come out yet, and room for those that go in
    std::vector<double> tops_;   // the highest sample of each of the last late_ frames and of those that go in
    std::vector<uint8_t> exact_; // and whether it is to come out as it is
    std::vector<float> gaps_;    // the highest value between each frame of tops_ and the next
    std::vector<Bound> bounds_;  // of the last frames, rising: the first is the least of them all
    size_t first_ = 0, last_ = 0;
    int64_t fed_ = 0;
    Levels now_;
    Mean means_[2];
    int64_t calm_ = 0; // for so many frames every level has been one
};

} // namespace srpss_audio
