#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "../base/loudness.h"

namespace srpss_audio {

// Whose loudness brings songs to one level.
enum class Leveling : uint8_t { Off, Track, Album };

// What is done to a song's level, and why it is no more.
struct Gain {
    enum class Limit : uint8_t {
        None,    // it gets what was asked for
        Peak,    // its highest sample allows no more
        Unknown, // nobody says how high it goes, so it is not made louder
        Speakers // it has more channels than the output, whose mixture may go no higher
    };

    Loudness::Source source = Loudness::Source::None; // who has asked. None: nobody
    bool album = false; // for the album and not for the song alone
    double asked = 0.0; // dB
    double given = 0.0; // dB, with what the speakers cost
    Limit limit = Limit::None;
    double level = 1.0; // what the numbers behind the speaker map are multiplied by

    bool operator==(const Gain &) const = default;
};

// The gain of a song of which `said` is known, `more` dB on top of it. `quieter` is what the speaker map has divided by, so
// that no mixture can be cut off: a loudness gain is taken from that first. Nothing passes full scale by it: a song is
// raised only as far as 1 dB below, because few files count what lies between two samples. `mixture`: how high the song goes
// on these very speakers when nothing is divided. Whoever knows it need not be careful: all of that comes back that has room.
// One that no song has is not known (Loudness::kHighest).
inline Gain gainOf(const Loudness &said, Leveling wish, double more, double quieter, double mixture = 0.0)
{
    constexpr double kRoom = 0.89125093813374556; // -1 dB
    const bool known = quieter > 1.0 && mixture > 0.0 && mixture <= Loudness::kHighest * quieter;
    const double back = known ? quieter : 1.0;
    const bool album = wish == Leveling::Album;
    const Loudness::Level &first = album ? said.album : said.track, &second = album ? said.track : said.album;
    const bool other = first.source == Loudness::Source::None; // the one that was wished for is not known
    const Loudness::Level &used = other ? second : first, &unused = other ? first : second;
    Gain gain;
    if (wish != Leveling::Off && used.source != Loudness::Source::None) {
        const double peak = known ? mixture : used.peak > 0.0 ? used.peak : unused.peak;
        const double room = back * (peak <= 0.0 ? 1.0 : peak > 1.0 ? 1.0 / peak : std::max(1.0, kRoom / peak));
        gain.source = used.source;
        gain.album = album != other;
        gain.asked = used.gain + more;
        const double wanted = std::pow(10.0, gain.asked / 20.0) * quieter;
        gain.level = std::min(wanted, room);
        if (wanted > room)
            gain.limit = quieter > 1.0 ? Gain::Limit::Speakers : peak <= 0.0 ? Gain::Limit::Unknown : Gain::Limit::Peak;
    } else if (quieter > 1.0) {
        gain.level = back / std::max(known ? mixture : 1.0, 1.0);
        if (gain.level < quieter)
            gain.limit = Gain::Limit::Speakers;
    }
    gain.given = 20.0 * std::log10(gain.level / quieter);
    return gain;
}

} // namespace srpss_audio
