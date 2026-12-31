#pragma once

#include <atomic>
#include <vector>

#include "onsets.h"

namespace srpss_audio {

// Where the beats of a song lie, from its beginning to its end. It is found once, when the song is measured, from all of it
// at once: so a quiet beginning gets its beats from where the drums play. Nothing in it follows the song while it is heard.
struct BeatMap {
    struct Beat {
        double second = 0.0;
        double clear = 0.0; // how far the sound on this beat and the ones around it stands out from that between them
        int place = 0;      // in its bar, from 0 on
    };
    static constexpr double kClear = 4.0; // from here on a beat is sure
    static constexpr double kCalmest = 72.0; // pulses a minute, and never twice as many

    // Only for selecting pulse density. A fitted clock can miss the boundary by a fraction of one onset sample.
    static double pulseTempo(double bpm, double clockSeconds);

    std::vector<Beat> beats; // empty: the song has none that can be heard
    int bar = 4;             // beats in one
    bool sure = false;       // all in all. What is not sure may still be right
    double speed = 0.0;      // 0 to 1: how far the next likely speed, half or double, stands behind this one. No sure sign
    // Seconds. The beats, or every other one of a fast song and one more between two of a slow one: so it is the same
    // whether the song was counted at its speed, at half or at double of it, which people do not agree on either.
    std::vector<double> pulse;
};

// Nothing is found when `stop` was set. It looks there several times in every tenth of a second.
BeatMap findBeats(const Onsets &onsets, const std::atomic<bool> &stop);

} // namespace srpss_audio
