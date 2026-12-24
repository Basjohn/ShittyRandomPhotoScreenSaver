#pragma once

#include <cmath>
#include <cstdint>
#include <utility>

namespace srpss_audio {

// What is known of a song's loudness, by what its file says and by what was measured. None of it belongs to unpacking:
// whether it is used is the listener's wish.
struct Loudness {
    // No song has a sample as high as this, 12 dB above full scale: sound that was packed with losses comes to about 2. What
    // says more speaks of a damaged place or counts in another scale, and one such number would make a whole song softer.
    // So it counts as nothing said: the song gets the gain that its loudness asks for and none that raises it.
    static constexpr double kHighest = 4.0;

    // Who says it, the least believed first. Measured: we ourselves (measure.h), and it counts as a tag would.
    enum class Source : uint8_t { None, Measured, Lame, SoundCheck, Box, Broadcast, Volume, ReplayGain, R128 };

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
            if (peak == 0.0 && highest > 0.0 && highest <= kHighest)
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
    double mixture = 0.0; // as `peak`, of a song with more channels when they are mixed to two. No file says it

    void add(const Loudness &other)
    {
        track.add(other.track);
        album.add(other.album);
    }
    // What was measured fills what the file leaves open. Where the file has any loudness of its own, that one holds: a song
    // that names only its own is not levelled by a measured album's.
    void fill(const Loudness &measured)
    {
        const bool silent = track.source == Source::None && album.source == Source::None;
        for (const auto &[into, from] : { std::pair { &track, &measured.track }, std::pair { &album, &measured.album } }) {
            if (silent)
                into->note(from->source, from->gain);
            into->notePeak(from->peak);
        }
        mixture = measured.mixture;
    }
    // The song's own, or else its album's.
    const Level &own() const { return track.source != Source::None ? track : album; }
    bool operator==(const Loudness &) const = default;
};

} // namespace srpss_audio
