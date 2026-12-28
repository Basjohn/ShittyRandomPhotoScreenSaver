#pragma once

#include <cstdint>
#include <vector>

namespace srpss_audio {

// How high a sound goes between its samples too, by the method of ITU-R BS.1770-4, annex 2: the values at four times 48 kHz,
// or as near to that as the rate goes. The weights are our own (lowPass), 24 for each place where the standard's example has
// 12: they read a tone at most 0.07 dB too high. The one owner of this for the pass that measures a song and for the limiter.
class TruePeak {
public:
    static constexpr int64_t kMostFed = 4096; // frames at once

    void begin(uint32_t rate, uint32_t channels); // nothing but silence so far
    // So many frames behind a place between two samples must be there before it is known. 0: at this rate the samples say
    // enough.
    int64_t ahead() const { return weights_.empty() ? 0 : kTaps / 2; }
    // Frames go in. `between`, if somebody wants to know: for each of them the highest value of all channels between the
    // frame that lies ahead() before it and the one behind that. Where none can pass `least` that is 0, and it costs nothing.
    void feed(const double *frames, int64_t count, float *between = nullptr, double least = 0.0);
    void finish(); // silence from here on
    double highest(); // since the last time that somebody asked. Full scale is 1

private:
    static constexpr uint32_t kTaps = 24;

    uint32_t channels_ = 0;
    std::vector<float> weights_; // kTaps for every place between two samples
    double most_ = 0.0;          // times as high as all the samples around it can a place be
    std::vector<float> lines_;   // channel after channel: the last kTaps - 1 frames, and room for those that come
    std::vector<float> places_;  // for whoever does not want to know
    float highest_ = 0.0f;
};

} // namespace srpss_audio
