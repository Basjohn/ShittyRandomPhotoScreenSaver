#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "../base/loudness.h"

namespace srpss_audio {

// Whose loudness brings songs to one level.
enum class Leveling : uint8_t { Off, Track, Album };

// So much a song is raised at most, for the ear and for the picture. A tag that asks for more is wrong, or the song is nearly
// silent and is to stay so.
constexpr double kMostRaised = 20.0; // dB

// What is done to a song's level, and why it is no more.
struct Gain {
    enum class Limit : uint8_t {
        None,     // it gets what was asked for
        Peak,     // its highest sample allows no more
        Unknown,  // nobody says how high it goes, so it is not made louder
        Speakers, // it has more channels than the output, whose mixture may go no higher
        Most      // no song is raised by more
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
// that no mixture can be cut off: a loudness gain is taken from that first. A song is raised only as far as its highest
// sample then lies 1 dB below full scale, because few files count what lies between two samples. That sample takes back all
// that a raise adds, and beyond that 3 dB at most: one place that goes higher is held by the limiter, and does not make the
// whole song soft. `mixture`: how high the song goes on these very speakers when nothing is divided. Whoever knows it need
// not be careful: all of that comes back that has room. It only ever gives back, however high it is.
inline Gain gainOf(const Loudness &said, Leveling wish, double more, double quieter, double mixture = 0.0)
{
    constexpr double kRoom = 0.89125093813374556;  // -1 dB
    constexpr double kLeast = 0.70794578438413791; // -3 dB
    const auto fits = [](double peak) { // what is so high may be multiplied by this
        return peak <= 0.0 ? 1.0 : peak > 1.0 ? 1.0 / peak : std::max(1.0, kRoom / peak);
    };
    const bool known = quieter > 1.0 && mixture > 0.0;
    const bool album = wish == Leveling::Album;
    const Loudness::Level &first = album ? said.album : said.track, &second = album ? said.track : said.album;
    const bool other = first.source == Loudness::Source::None; // the one that was wished for is not known
    const Loudness::Level &used = other ? second : first, &unused = other ? first : second;
    Gain gain;
    if (wish != Leveling::Off && used.source != Loudness::Source::None) {
        const double peak = used.peak > 0.0 ? used.peak : unused.peak;
        gain.source = used.source;
        gain.album = album != other;
        gain.asked = used.gain + more;
        const double wanted = std::pow(10.0, std::min(gain.asked, kMostRaised) / 20.0) * quieter;
        double room = std::max(fits(peak), kLeast * std::min(wanted, 1.0));
        if (known)
            room = std::max(room, quieter * fits(mixture));
        gain.level = std::min(wanted, room);
        if (wanted > room)
            gain.limit = quieter > 1.0 ? Gain::Limit::Speakers : peak <= 0.0 ? Gain::Limit::Unknown : Gain::Limit::Peak;
        else if (gain.asked > kMostRaised)
            gain.limit = Gain::Limit::Most;
    } else if (quieter > 1.0) {
        gain.level = known ? std::max(1.0, quieter / std::max(mixture, 1.0)) : 1.0;
        if (gain.level < quieter)
            gain.limit = Gain::Limit::Speakers;
    }
    gain.given = 20.0 * std::log10(gain.level / quieter);
    return gain;
}

} // namespace srpss_audio
