#pragma once

#include <array>
#include <cstdint>
#include <functional>
#include <vector>

#include "../base/format.h"
#include "fourier.h"
#include "voice.h"

namespace srpss_audio {

// Voice Boost: the leading voice's overtones are raised along its line (VoiceLine), by one amount for the whole song. The
// most of it goes to what both sides share, for there a voice stands, and some to each side as it is, so that one that is
// spread wide does not fall behind. Nothing here follows how loud anything is: twice as loud in is exactly twice as loud out.
//
// It says what is to be added to a sound and changes nothing itself. That hangs on the sound around a place and on the line,
// not on what was asked for before.
class Lift {
public:
    static constexpr double kMore = 9.0;        // dB
    static constexpr double kSteady = 2.0;      // and so many under it, all the time, on what both sides share: for what has no height
    static constexpr double kQuieter = 3.8;     // so many dB softer a song with a line is played, or it would be louder as a whole
    static constexpr double kMostSeconds = 0.4; // of ahead() and memory() together

    explicit Lift(const Format &stream);

    const Format stream;

    int64_t hop() const { return hop_; }
    int64_t ahead() const { return 5 * hop_; }  // what is added to a frame hangs on so many behind it,
    int64_t memory() const { return 5 * hop_; } // and so many before it

    using Sound = std::function<void(double *to, int64_t place, int64_t count)>; // the stream's frames, silent where there are none
    using Tones = std::function<VoiceLine::Tone(int64_t place)>;

    // What was found out for the last places, so that it is not found out twice. It must be thrown away when the sound or the
    // line is another one.
    struct Trail {
        struct Look {
            int64_t block = -1;
            std::vector<double> spectra, powers;
        };
        std::array<Look, 8> looks;
        int64_t made = -1;        // the block whose second half is `half`
        bool isMade = false;      // it adds anything
        std::vector<double> half, now, sound, work, room;
    };
    // What is to be added to the frames from the hop's `part`-th beginning on, for every channel. False: nothing.
    bool raise(Trail &trail, double *to, int64_t part, const Sound &sound, const Tones &tones) const;

private:
    static constexpr size_t kOut = 3; // left, right and centre

    const Trail::Look &look(Trail &trail, int64_t block, const Sound &sound) const;
    bool make(Trail &trail, int64_t block, const Sound &sound, const Tones &tones) const;

    const uint32_t channels_;
    const int64_t hop_;
    const size_t size_, lines_;
    const Fourier fourier_;
    int at_[kOut] = { -1, -1, -1 }; // their channels
    std::vector<double> range_;     // how much of a voice there is in every frequency
};

} // namespace srpss_audio
