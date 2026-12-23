#pragma once

#include <cstdint>
#include <vector>

namespace srpss_audio {

// Keeps every number within full scale: the last stage before the volume. It looks ahead. Where a sample would pass full
// scale, the sound around it becomes quieter in time, all channels alike, and comes back slowly behind it: nothing is cut
// off. A sound that stays within full scale goes through bit for bit.
class Limiter {
public:
    static constexpr int64_t kMostFed = 4096; // frames at once

    Limiter(uint32_t rate, uint32_t channels);

    // What it remembers of all the frames before: the levels it had come back to.
    struct Levels {
        double quick = 1.0, slow = 1.0;
    };

    // How many frames behind the one that comes out it must know.
    int64_t ahead() const { return ahead_; }
    void begin(); // nothing came before
    // `count` frames go in, and as many come out in their place: those that lie ahead() before them, at first silence.
    // `changed` says of each that comes out whether its numbers are other ones now, `after`, if somebody wants to know, of
    // each that goes in what is remembered behind it.
    void pass(double *frames, int64_t count, uint8_t *changed, Levels *after);
    // It has begun once more, and the last ahead() + 1 frames of an earlier time have gone in again. This is what it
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
    // The level that a frame may have, by its highest sample.
    struct Bound {
        int64_t frame = 0, level = 0;
    };

    int64_t least(int64_t level);
    int64_t levelOf(double highest);

    const uint32_t channels_;
    const int64_t ahead_;
    const double quickShare_, slowShare_, chargeShare_;
    std::vector<double> line_;   // the frames that have not come out yet, and room for those that go in
    std::vector<Bound> bounds_;  // of the last frames, rising: the first is the least of them all
    size_t first_ = 0, last_ = 0;
    int64_t fed_ = 0;
    Levels now_;
    Mean means_[2];
    int64_t calm_ = 0; // for so many frames every level has been one
};

} // namespace srpss_audio
