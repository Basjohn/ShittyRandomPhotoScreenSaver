#pragma once

#include <atomic>
#include <vector>

#include "onsets.h"

namespace srpss_audio {

// Where the beats of a song lie, from its beginning to its end. It is found once, when the song is measured, from all of it
// at once: so a quiet beginning gets its beats from where the drums play. Nothing in it follows the song while it is heard.
// What was found is then judged beat by beat, by other signs than those it was found by. Only the pulse is for somebody who
// has to rely on it: it is silent wherever the song does not bear the beats out.
struct BeatMap {
    struct Beat {
        double second = 0.0;
        // How far the sound on this beat and the ones around it stands out from that between them. It does not say how likely the
        // beat is right: clear beats are wrong as often as faint ones, so nobody may weigh by it.
        double clear = 0.0;
        int place = 0;      // in its bar, from 0 on
    };
    static constexpr double kClear = 4.0; // from here on a beat is clearly heard here, and nowhere else beside it as well
    static constexpr double kCalmest = 72.0; // pulses a minute, and never twice as many

    // Only for selecting pulse density. A fitted clock can miss the boundary by a fraction of one onset sample.
    static double pulseTempo(double bpm, double clockSeconds);

    std::vector<Beat> beats; // empty: the song has none that can be heard. Else without a gap, whatever is known of each
    int bar = 4;             // beats in one
    bool sure = false;       // all in all: the pulse can be relied on wherever there is one. What is not sure may still be right
    double speed = 0.0;      // 0 to 1: how far the next likely speed, half or double, stands behind this one. No sure sign
    // Seconds. The beats, or every other one of a fast song and one more between two of a slow one: so it is the same
    // whether the song was counted at its speed, at half or at double of it, which people do not agree on either. None where
    // the beats are not borne out: a gap in it says that nobody knows.
    std::vector<double> pulse;
};

// Nothing is found when `stop` was set. It ends within a few hundredths of a second: 6 ms in a song, about 50 in a set of an hour.
BeatMap findBeats(const Onsets &onsets, const std::atomic<bool> &stop);

} // namespace srpss_audio
