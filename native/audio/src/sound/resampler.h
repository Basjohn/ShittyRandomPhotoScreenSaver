#pragma once

#include <cstdint>
#include <memory>
#include <vector>

namespace srpss_audio {

// The filter between two rates: a windowed sinc with a linear phase. It lets everything through up to 20 kHz of 44.1 kHz,
// and as much of every other rate, is 180 dB down where the lower rate can hold nothing any more, and in between it falls.
// So there is neither folding nor an image, and no compromise at the edge but the one between 20 and 22.05 kHz.
class RateFilter {
public:
    RateFilter(uint32_t from, uint32_t to);

    const uint32_t from, to;
    const uint32_t up, down; // `up` frames come out for `down` that go in
    const uint32_t taps;     // frames that make one new frame; a multiple of 4

    // The weights for a frame that lies phase / up behind an old one. Most pairs of rates have a row for every such
    // place. For the few that would need too many, the row is computed into `room` from finer ones beside it.
    const double *row(uint32_t phase, double *room) const;

private:
    bool exact_;
    std::vector<double> rows_;
};

// One sound on its way from one rate to the other. The filter's delay is taken out: the first frame that comes out belongs
// to the moment of frame 0, and it ends where the sound ends. The same numbers come out however it is cut into pieces.
class Resampler {
public:
    static constexpr int64_t kMostFed = 1024; // frames at once

    Resampler(std::shared_ptr<const RateFilter> filter, uint32_t channels);

    // How many frames before frame 0 still have a say in it.
    int64_t reach() const { return filter_->taps / 2 - 1; }
    // Starts anew. The next `before` frames that are fed lie before frame 0. What is not fed counts as silence. The first
    // frame that comes out lies phase / up behind frame 0.
    void begin(int64_t before, uint32_t phase = 0);
    // Only when make() has given all it can.
    void feed(const double *frames, int64_t count);
    void finish(); // behind what was fed there is only silence
    bool finished() const { return end_ >= 0; }

    // How many frames make() could give if `more` were fed first and, with `last`, nothing came behind them.
    int64_t ready(int64_t more = 0, bool last = false) const;
    int64_t make(double *to, int64_t wanted);

private:
    void append(const double *frames, int64_t count);

    std::shared_ptr<const RateFilter> filter_;
    uint32_t channels_;
    int64_t room_;
    std::vector<double> past_; // channel after channel, `room_` frames of each
    std::vector<double> row_;
    int64_t held_ = 0; // frames in it
    int64_t at_ = 0;   // the first of the `taps` that make the next frame
    int64_t end_ = -1; // where the sound ended
    uint32_t phase_ = 0;
};

} // namespace srpss_audio
