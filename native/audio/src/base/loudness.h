#pragma once

#include <cmath>
#include <cstdint>

namespace srpss_audio {

// What a file says about its loudness. None of it belongs to unpacking: whether it is used is the listener's wish.
struct Loudness {
    // Who says it, the least believed first.
    enum class Source : uint8_t { None, Lame, SoundCheck, Box, Broadcast, Volume, ReplayGain, R128 };

    struct Level {
        Source source = Source::None;
        double gain = 0.0; // dB that bring it to -18 LUFS
        double peak = 0.0; // its highest sample, full scale being 1. 0: nobody says

        // The better source wins, and of two equal ones the first.
        void note(Source who, double decibels)
        {
            if (who > source && std::abs(decibels) <= 64.0) // more is no loudness
                source = who, gain = decibels;
        }
        void notePeak(double highest)
        {
            if (peak == 0.0 && highest > 0.0 && highest <= 256.0)
                peak = highest;
        }
        // The highest sample is the better source's too: an MP3 whose gain was changed has the old one in its header.
        void add(const Level &other)
        {
            if (other.peak > 0.0 && (peak == 0.0 || other.source > source))
                peak = other.peak;
            note(other.source, other.gain);
        }
        bool operator==(const Level &) const = default;
    };
    Level track, album;

    void add(const Loudness &other)
    {
        track.add(other.track);
        album.add(other.album);
    }
    bool operator==(const Loudness &) const = default;
};

} // namespace srpss_audio
