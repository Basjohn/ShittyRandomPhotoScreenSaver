#pragma once

#include <memory>
#include <vector>

#include "../sound/resampler.h"
#include "../sound/speakers.h"
#include "deck.h"

namespace srpss_audio {

// A deck's sound the way the stream needs it: for its speakers and at its rate. Where the track is like the stream already,
// the deck's numbers pass straight through. Used by the mixer's thread alone.
class Voice {
public:
    // The deck is open. `filter` leads from its rate to the stream's; null: they are the same.
    Voice(std::shared_ptr<Deck> deck, const Format &stream, std::shared_ptr<const RateFilter> filter);

    uint64_t track() const { return deck_->id(); }
    uint32_t rate() const { return deck_->format().rate; }
    uint8_t depth() const { return depth_; } // Take::depth() of what it gives

    // The next frame is this one of the track. A deck that has never been anywhere stands at frame 0 without a seek. With
    // another rate the filter first hears what lies before the place, so the sound is there as if it had always played.
    void begin(int64_t frame, bool seek);
    int64_t waiting(bool &all); // frames of the stream that are there now, and whether that is all that will come
    int64_t mix(double *to, int64_t wanted);
    int64_t place() const; // the track's frame that the next one falls on

private:
    int64_t take(double *to, int64_t wanted);

    const std::shared_ptr<Deck> deck_;
    const SpeakerMap map_;
    const uint32_t channels_; // of the stream
    std::unique_ptr<Resampler> resampler_;
    int64_t up_ = 1, down_ = 1; // `up_` frames of the stream are `down_` of the track
    uint8_t depth_;
    int64_t begins_ = 0, made_ = 0;
    std::vector<double> taken_, fed_;
};

} // namespace srpss_audio
