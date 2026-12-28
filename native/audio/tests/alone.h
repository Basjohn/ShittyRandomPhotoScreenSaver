#pragma once

#include "../src/sound/limiter.h"
#include "numbers.h"
#include "player.h"

namespace test {

inline double highestOf(const Numbers &sound)
{
    double most = 0;
    for (const double value : sound)
        most = larger(most, std::abs(value));
    return most;
}

// On a device that is ours alone, at full volume and with nothing done to it, a song comes out as its decoder gives it, number
// by number. Only what passes full scale itself is held there.
inline void proveOwn(const Bytes &file, const Bytes &sound, const srpss_audio::Format &format)
{
    const Case at("played alone");
    const auto frames = int64_t(sound.size() / format.frameBytes());
    Player player;
    player.track(file, 1);
    player.send(Kind::Play);
    const Bytes got = player.run(frames);
    CHECK(player.output.format() == format);
    player.clean();
    if (highestOf(numbers(sound, format.type)) <= 1.0)
        checkBytes(got, sound, format.frameBytes(), "at the device");
    else
        CHECK(got.size() == sound.size() && highestOf(numbers(got, format.type)) <= 1.0);
}

// What the limiter does to a song on a shared device.
struct Turned {
    double share = 0.0;   // of its frames, in percent
    double deepest = 0.0; // dB
    double longest = 0.0; // milliseconds without a frame of its own
};

// `samples`: as if only they counted, and nothing between them.
inline Turned turnedDown(const Bytes &sound, const srpss_audio::Format &format, bool samples)
{
    constexpr int64_t kPiece = srpss_audio::Limiter::kMostFed;
    constexpr double kShows = 0x1p-10; // a channel more that has this value all the time shows the level itself
    const uint32_t channels = format.channels + 1;
    const auto frames = int64_t(sound.size() / format.frameBytes());
    srpss_audio::Limiter limiter(format.rate, channels);
    srpss_audio::TruePeak peak;
    peak.begin(format.rate, channels);
    const std::vector<uint8_t> all(static_cast<size_t>(kPiece), uint8_t(samples));
    std::vector<uint8_t> changed(static_cast<size_t>(kPiece));
    Numbers piece(static_cast<size_t>(kPiece) * channels);
    Turned is;
    double before = 1.0, steepest = 0.0;
    int64_t down = 0, many = 0;
    for (int64_t at = 0; at < frames + limiter.ahead(); at += kPiece) {
        for (int64_t i = 0; i < kPiece; ++i)
            for (uint32_t c = 0; c < channels; ++c)
                piece[size_t(i) * channels + c] = c + 1 == channels ? kShows
                    : at + i < frames ? valueAt(sound, format.type, size_t(at + i) * format.channels + c) : 0.0;
        peak.feed(piece.data(), kPiece);
        limiter.pass(piece.data(), kPiece, all.data(), changed.data(), nullptr);
        for (int64_t i = std::max<int64_t>(limiter.ahead() - at, 0); i < std::min(kPiece, frames + limiter.ahead() - at); ++i) {
            const double level = piece[size_t(i + 1) * channels - 1] / kShows;
            steepest = larger(steepest, std::abs(level - before));
            before = level;
            is.deepest = std::min(is.deepest, decibels(level));
            down = changed[size_t(i)] ? down + 1 : 0;
            many += changed[size_t(i)];
            is.longest = larger(is.longest, 1000.0 * double(down) / format.rate);
        }
    }
    is.share = 100.0 * double(many) / double(std::max<int64_t>(frames, 1));
    CHECK(samples || peak.highest() > 1.0f || many == 0);
    // It turns down over the time it has, gently at both ends: twice as steep in the middle as a straight line.
    const double turn = double(limiter.ahead() - peak.ahead());
    CHECK(steepest <= (1.0 - std::pow(10.0, is.deepest / 20.0)) * 2.1 / turn + 1e-9);
    return is;
}

} // namespace test
