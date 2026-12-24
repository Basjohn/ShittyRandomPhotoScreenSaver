// What happens to the numbers between the file and the output: another rate, other speakers, the volume, the last rounding.
// The figures the design page promises are measured here, against tones that are computed and not against another library.
#include <bit>
#include <limits>

#include "../src/sound/limiter.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr double kInaudible = 3.1622776601683795e-8; // -150 dB of full scale
constexpr int64_t kSecond = 48000;

std::string named(uint32_t from, uint32_t to) { return std::to_string(from) + " to " + std::to_string(to) + " Hz"; }

// The usual rates in both directions, far apart ones, and those of old and odd machines, whose filters share their rows.
constexpr std::pair<uint32_t, uint32_t> kRates[] = {
    { 44100, 48000 }, { 48000, 44100 }, { 88200, 48000 }, { 96000, 44100 }, { 96000, 48000 }, { 192000, 48000 },
    { 192000, 44100 }, { 44100, 96000 }, { 44100, 192000 }, { 48000, 192000 }, { 22050, 48000 }, { 8000, 48000 },
    { 47952, 44100 }, { 44056, 48000 }, { 44099, 48000 }, { 48000, 44101 },
};

// The loudest that is left of sound[first, last) when its tone of this frequency is taken out.
double besidesTone(const Numbers &sound, size_t first, size_t last, double frequency, uint32_t rate)
{
    double ss = 0, sc = 0, cc = 0, ys = 0, yc = 0, most = 0;
    const auto at = [&](size_t i) { return std::polar(1.0, kTurn * frequency * double(i) / double(rate)); };
    for (size_t i = first; i < last; ++i) {
        const double s = at(i).imag(), c = at(i).real();
        ss += s * s, sc += s * c, cc += c * c, ys += sound[i] * s, yc += sound[i] * c;
    }
    const double whole = ss * cc - sc * sc, a = (ys * cc - yc * sc) / whole, b = (yc * ss - ys * sc) / whole;
    for (size_t i = first; i < last; ++i)
        most = std::max(most, std::abs(sound[i] - a * at(i).imag() - b * at(i).real()));
    return most;
}

Sound steady(uint32_t channels, uint32_t bits, int32_t value, int64_t frames)
{
    return { 48000, channels, bits, std::vector<int32_t>(size_t(frames) * channels, value) };
}

} // namespace

TEST(a_tone_at_another_rate_is_the_same_tone)
{
    double furthest = 0, loudest = 0;
    std::string most;
    for (const auto &[from, to] : kRates) {
        const Case pair(named(from, to));
        const Filter filter = std::make_shared<const RateFilter>(from, to);
        const double low = std::min(from, to) / 2.0, flat = low * 20000.0 / 22050.0;
        const int64_t frames = int64_t(filter->taps) * 2 + 3000 * int64_t(std::max(1u, from / to));
        const size_t edge = size_t(uint64_t(filter->taps) * filter->up / filter->down) / 2 + 2; // where it begins from silence
        double apart = 0, left = 0;
        for (int i = 0; i <= 24; ++i) {
            // Up to 20 kHz of 44.1 kHz, and as much of the others: level, moment, images and noise, all in one number.
            const double frequency = 20.0 + (flat - 20.0) * i / 24.0;
            const Numbers got = resampled(filter, tone(frequency, from, frames));
            const Numbers wanted = tone(frequency, to, int64_t(got.size()));
            CHECK(got.size() > 3 * edge);
            for (size_t k = edge; k < got.size() - edge; ++k)
                apart = std::max(apart, std::abs(got[k] - wanted[k]));
        }
        for (int i = 0; i <= 12; ++i) {
            if (from > to) { // what the new rate cannot hold is gone, not folded to somewhere else
                const double frequency = low * 1.0001 + (from * 0.4999 - low * 1.0001) * i / 12.0;
                const Numbers got = resampled(filter, tone(frequency, from, frames));
                for (size_t k = edge; k < got.size() - edge; ++k)
                    left = std::max(left, std::abs(got[k]));
            } else { // where the filter falls, a tone gets quieter and still brings no image along
                const double frequency = flat + (low * 0.9999 - flat) * i / 12.0;
                const Numbers got = resampled(filter, tone(frequency, from, frames));
                left = std::max(left, besidesTone(got, edge, got.size() - edge, frequency, to));
            }
        }
        const Case figures("furthest " + shown(decibels(apart)) + " dB, folded or image " + shown(decibels(left)) + " dB");
        CHECK(apart <= kInaudible);
        CHECK(left <= kInaudible);
        if (apart > furthest)
            most = named(from, to);
        furthest = std::max(furthest, apart);
        loudest = std::max(loudest, left);
    }
    note("furthest from the true tone, 20 Hz to 20 kHz: " + shown(decibels(furthest)) + " dB (" + most + "); folding and images: "
         + shown(decibels(loudest)) + " dB");
    const RateFilter usual(44100, 48000);
    note(named(44100, 48000) + ": " + std::to_string(usual.taps) + " frames long, " + std::to_string(usual.up) + " rows");
}

TEST(another_rate_gives_the_same_numbers_however_the_sound_is_cut)
{
    Random random(5);
    constexpr uint32_t channels = 3;
    Numbers sound(9000 * channels);
    for (double &value : sound)
        value = 2.0 * random.unit() - 1.0;
    for (const auto &[from, to] : kRates) {
        const Case pair(named(from, to));
        const Filter filter = std::make_shared<const RateFilter>(from, to);
        const Numbers whole = resampled(filter, sound, channels);
        for (uint64_t seed = 2; seed < 5; ++seed)
            CHECK(resampled(filter, sound, channels, 0, seed) == whole);
        // From its middle, once the filter has heard what lies before.
        for (const int64_t least : { int64_t(1), int64_t(5000) }) {
            const int64_t turns = (least + filter->down - 1) / filter->down, place = turns * filter->down;
            if (place >= 9000)
                continue;
            const int64_t before = std::min<int64_t>(filter->taps / 2 - 1, place);
            const Numbers rest(sound.begin() + ptrdiff_t(place - before) * channels, sound.end());
            const Numbers wanted(whole.begin() + ptrdiff_t(turns * filter->up) * channels, whole.end());
            CHECK(resampled(filter, rest, channels, before, 9) == wanted);
        }
    }
}

TEST(another_rate_keeps_the_length_and_what_does_not_move)
{
    for (const auto &[from, to] : kRates) {
        const Case pair(named(from, to));
        const Filter filter = std::make_shared<const RateFilter>(from, to);
        for (const int64_t frames : { int64_t(0), int64_t(1), int64_t(2), int64_t(441), int64_t(4097), int64_t(9000) }) {
            const Case length(std::to_string(frames) + " frames");
            const Numbers got = resampled(filter, Numbers(size_t(frames), 0.7));
            CHECK_SAME(int64_t(got.size()), (frames * to + from - 1) / from); // it ends where the sound ends
            const size_t edge = size_t(uint64_t(filter->taps) * filter->up / filter->down) / 2 + 2;
            for (size_t k = edge; k + edge < got.size(); ++k)
                CHECK(std::abs(got[k] - 0.7) < 1e-13);
        }
    }
}

TEST(every_arrangement_of_speakers_fits_every_other)
{
    const auto of = [](uint32_t channels, uint32_t layout) { return Format { 48000, channels, layout, SampleType::F64, 64, false }; };
    // Channel after channel, what each of the output's speakers gets of it.
    const auto weights = [](const Format &from, const Format &to) {
        const SpeakerMap map(from, to);
        std::vector<Numbers> all;
        for (uint32_t c = 0; c < from.channels; ++c) {
            Numbers frame(from.channels), heard(to.channels);
            frame[c] = 1.0;
            map.apply(frame.data(), heard.data(), 1);
            all.push_back(heard);
        }
        return all;
    };
    const auto speaker = [](uint32_t layout, uint32_t channel) {
        for (; channel > 0; --channel)
            layout &= layout - 1;
        return layout & (~layout + 1);
    };
    const auto mirrored = [](uint32_t one) {
        constexpr uint32_t pairs[][2] = { { FrontLeft, FrontRight }, { BackLeft, BackRight }, { SideLeft, SideRight },
                                          { FrontLeftOfCenter, FrontRightOfCenter } };
        for (const auto &pair : pairs)
            if (one == pair[0] || one == pair[1])
                return pair[0] + pair[1] - one;
        return one;
    };
    std::vector<uint32_t> layouts { FrontLeft | FrontRight | LowFrequency, 0x60F, 0xFF, 0x107, 0x63F, 0x603 };
    for (uint32_t channels = 1; channels <= 8; ++channels)
        layouts.push_back(usualLayout(channels));
    for (const uint32_t theirs : layouts)
        for (const uint32_t ours : layouts) {
            const Case pair("layout " + std::to_string(theirs) + " to " + std::to_string(ours));
            const Format from = of(uint32_t(std::popcount(theirs)), theirs), to = of(uint32_t(std::popcount(ours)), ours);
            const std::vector<Numbers> all = weights(from, to);
            CHECK_SAME(SpeakerMap(from, to).nothing(), theirs == ours);
            Numbers sums(to.channels);
            for (uint32_t f = 0; f < from.channels; ++f) {
                double heard = 0;
                for (uint32_t t = 0; t < to.channels; ++t) {
                    CHECK(all[f][t] >= 0.0);
                    sums[t] += all[f][t];
                    heard += all[f][t];
                    for (uint32_t g = 0; g < from.channels; ++g)
                        for (uint32_t u = 0; u < to.channels; ++u)
                            if (speaker(theirs, g) == mirrored(speaker(theirs, f)) && speaker(ours, u) == mirrored(speaker(ours, t)))
                                CHECK(std::abs(all[f][t] - all[g][u]) < 1e-15); // left is treated as right is
                }
                CHECK((heard > 0.0) == (speaker(theirs, f) != LowFrequency || (ours & LowFrequency)));
            }
            for (const double sum : sums)
                CHECK(sum <= 1.0 + 1e-12); // nothing can become louder than full scale
        }

    const double half = std::sqrt(0.5), all = 1.0 + 2.0 * half;
    const auto is = [](const Numbers &got, const Numbers &wanted) {
        CHECK_SAME(got.size(), wanted.size());
        for (size_t i = 0; i < got.size(); ++i)
            CHECK(std::abs(got[i] - wanted[i]) < 1e-15);
    };
    const Format mono = of(1, 0x4), stereo = of(2, 0x3), five = of(6, 0x3F);
    is(weights(mono, stereo)[0], { 1.0, 1.0 });
    is(weights(stereo, mono)[1], { 0.5 });
    is(weights(stereo, five)[1], { 0.0, 1.0, 0.0, 0.0, 0.0, 0.0 });
    is(weights(five, stereo)[0], { 1.0 / all, 0.0 });
    is(weights(five, stereo)[2], { half / all, half / all });
    is(weights(five, stereo)[3], { 0.0, 0.0 });
    is(weights(five, stereo)[5], { 0.0, half / all });
    // Only what keeps every number and loses none may leave the last rounding alone.
    CHECK(SpeakerMap(mono, stereo).moves() && SpeakerMap(stereo, five).moves() && SpeakerMap(of(6, 0x60F), five).moves());
    CHECK(!SpeakerMap(stereo, mono).moves() && !SpeakerMap(five, stereo).moves() && !SpeakerMap(of(3, 0xB), stereo).moves());
    CHECK(SpeakerMap(of(12, 0), of(12, 0)).nothing() && !SpeakerMap(of(12, 0), stereo).moves());
}

TEST(a_running_stream_takes_songs_of_every_rate_and_number_of_channels)
{
    for (const auto &[rate, frames] : { std::pair { 44100u, int64_t(66150) }, std::pair { 96000u, int64_t(96001) } }) {
        const Case song(std::to_string(rate) + " Hz");
        const Sound first = makeLoud(48000, 2, 16, 3 * kSecond);
        Sound second = makeSound(rate, 1, 24, frames);
        for (int32_t &sample : second.samples)
            sample /= 4; // between the samples of noise at full scale the sound goes far beyond it
        Player player(stream(SampleType::F32));
        player.track(makeWav(first), 1);
        player.send(Kind::Play);
        Numbers got = numbers(player.run(kSecond), SampleType::F32);
        for (size_t i = 0; i < got.size(); ++i)
            CHECK_SAME(got[i], double(first.samples[i]) / 32768.0);
        CHECK(player.state().pure);
        CHECK_SAME(player.state().format.bits, 16u);
        CHECK_SAME(player.state().given.bits, 32u);

        Numbers mono;
        for (const int32_t sample : second.samples)
            mono.push_back(double(sample) / 8388608.0);
        const Numbers wanted = resampled(std::make_shared<const RateFilter>(rate, 48000), mono);
        player.track(makeWav(second), 2);
        got = numbers(player.run(kSecond), SampleType::F32);
        const int64_t begins = player.begins(2, 0).sound - kSecond;
        CHECK(begins > 0 && begins < kSecond / 10);
        CHECK(!player.state().pure);
        CHECK_SAME(player.state().where(2 * kSecond).frame, (kSecond - begins) * rate / 48000);
        const Numbers rest = numbers(player.run(kSecond), SampleType::F32);
        got.insert(got.end(), rest.begin(), rest.end());
        for (size_t i = 0; i < got.size() / 2 - size_t(begins); ++i)
            for (size_t c = 0; c < 2; ++c) {
                const Case at("frame " + std::to_string(i));
                CHECK_SAME(got[(size_t(begins) + i) * 2 + c], i < wanted.size() ? double(float(wanted[i])) : 0.0);
            }
        const State state = player.state();
        CHECK_SAME(player.output.opened(), 1u);
        CHECK(state.phase == State::Phase::Ended);
        CHECK_SAME(state.where(state.clock.at(player.output.now())).frame, frames); // and not behind the song's end
        player.clean();
    }
}

TEST(a_jump_in_a_song_of_another_rate_is_as_exact)
{
    constexpr double frequency = 997.0;
    std::vector<float> samples;
    for (const double value : tone(frequency, 44100, 6 * 44100))
        samples.push_back(float(0.5 * value));
    const auto at = [](double frame) { return 0.5 * std::sin(kTurn * frequency * frame / 44100.0); };
    Player player(stream(SampleType::F64, 1));
    player.track(floatWav(44100, 1, samples), 1);
    player.send(Kind::Play);
    player.run(kSecond / 2);
    int64_t sounded = kSecond / 2;
    Segment old = player.state().segments.back();
    constexpr double pace = 44100.0 / 48000.0;
    double furthest = 0;
    for (const int64_t place : { int64_t(100001), int64_t(50), int64_t(1), int64_t(200000) }) {
        const Case to("to " + std::to_string(place));
        player.send(Kind::Seek, place);
        const Numbers got = numbers(player.run(kSecond / 4), SampleType::F64);
        const Segment now = player.begins(1, place);
        for (int64_t i = 0; i < kSecond / 4; ++i) {
            const int64_t sound = sounded + i;
            const double frame = double(place) + double(sound - now.sound) * pace;
            if (sound >= now.sound && frame < 200.0)
                continue; // the song has just begun, out of silence and not out of a tone
            const double before = at(double(old.frame) + double(sound - old.sound) * pace);
            const double level = std::clamp(double(sound - now.sound) / 1440.0, 0.0, 1.0);
            furthest = std::max(furthest, std::abs(got[size_t(i)] - before * (1.0 - level) - at(frame) * level));
        }
        const Case figure("furthest " + shown(decibels(furthest)) + " dB");
        CHECK(furthest < 1e-7); // the samples are 32 bit floats
        sounded += kSecond / 4;
        old = now;
    }
    note("furthest from the true tone over four jumps: " + shown(decibels(furthest)) + " dB");
    player.clean();
}

TEST(moving_the_volume_adds_nothing_to_the_sound)
{
    // A tone while the volume runs from 1 to 0.05 in sixty steps a second, as a dragged slider sends them. What is then to be
    // heard beside the tone is what moving it has added.
    std::vector<float> samples;
    for (const double value : tone(1000.0, 48000, 3 * kSecond))
        samples.push_back(float(0.5 * value));
    Player player(stream(SampleType::F64, 1));
    player.track(floatWav(48000, 1, samples), 1);
    player.send(Kind::Play);
    Numbers got = numbers(player.run(12000), SampleType::F64);
    for (int step = 1; step <= 60; ++step) {
        player.volume(1.0 - 0.95 * step / 60.0);
        const Numbers more = numbers(player.run(800), SampleType::F64);
        got.insert(got.end(), more.begin(), more.end());
    }
    const Numbers more = numbers(player.run(12000), SampleType::F64);
    got.insert(got.end(), more.begin(), more.end());

    const double figure = addedToTone(got, 0, 1000.0, 48000, 500.0);
    note("a dragged volume adds " + shown(figure) + " dB to a tone, farther than 500 Hz beside it");
    CHECK(figure < -120.0);
    player.clean();
}

TEST(the_volume_is_followed_at_once_and_ends_exactly_where_it_was_set)
{
    Player player(stream(SampleType::F64, 1));
    player.volume(0.25); // before there is any track
    player.settle();
    CHECK(player.state().results.back().kind == Result::Kind::Done);
    player.track(makeWav(steady(1, 16, 16384, 20 * kSecond)), 1);
    player.send(Kind::Play);
    CHECK(numbers(player.run(kSecond / 10), SampleType::F64) == Numbers(size_t(kSecond / 10), 0.125)); // from the first frame on
    CHECK(!player.state().pure);

    const auto follow = [&player](double from, double to) {
        const Case at("from " + std::to_string(from) + " to " + std::to_string(to));
        const Numbers got = numbers(player.run(kSecond * 3 / 10), SampleType::F64);
        double last = from;
        for (const double value : got) {
            CHECK((value - last) * (to - from) >= 0.0 && (to - value) * (to - from) >= 0.0); // straight there, never beyond
            CHECK(std::abs(value - last) <= std::abs(to - from) / 500.0);
            last = value;
        }
        CHECK(std::abs(got[2400] - to) <= std::abs(to - from) * 0.01); // after 50 ms it is there for the ear
        CHECK(Numbers(got.end() - 2400, got.end()) == Numbers(2400, to));
    };
    player.volume(0.2);
    follow(0.125, 0.1);
    player.mute(true);
    follow(0.1, 0.0);
    player.volume(0.16);
    CHECK(numbers(player.run(kSecond / 10), SampleType::F64) == Numbers(size_t(kSecond / 10), 0.0));
    CHECK(player.state().muted);
    CHECK_SAME(player.state().volume, 0.16);
    player.mute(false);
    follow(0.0, 0.08); // the one that was set, and at once

    for (const double wrong : { 1.001, -0.001, std::numeric_limits<double>::quiet_NaN() }) {
        player.volume(wrong);
        player.settle();
        CHECK(player.state().results.back().kind == Result::Kind::Refused);
    }
    CHECK_SAME(player.state().volume, 0.16);

    // While it stands nobody hears the volume move: it goes on at the new one, under its own fade.
    player.send(Kind::Pause);
    player.run(kSecond / 10);
    player.volume(0.1);
    player.run(kSecond / 10);
    player.send(Kind::Play);
    const Numbers got = numbers(player.run(kSecond / 10), SampleType::F64);
    for (int64_t i = 0; i < 1440; ++i)
        CHECK(std::abs(got[size_t(i)] - 0.05 * double(i) / 1440.0) < 1e-12);
    CHECK(Numbers(got.begin() + 1440, got.end()) == Numbers(got.size() - 1440, 0.5 * 0.1));
    player.clean();
}

TEST(the_volume_grows_louder_slowly_whoever_asks_for_it)
{
    // Ten times as much in each second is 20 dB. Nothing may be louder than that at any frame, and it may not lag behind.
    Player player(stream(SampleType::F64, 1));
    player.volume(0.01);
    player.track(makeWav(steady(1, 16, 16384, 60 * kSecond)), 1);
    player.send(Kind::Play);
    player.run(kSecond / 5);
    const auto may = [](double from, double to, int64_t frames) {
        return 0.5 * std::min(to, std::max(from, 0.001) * std::pow(10.0, double(frames) / double(kSecond)));
    };
    // `before`: so many frames it has been rising unheard.
    const auto climb = [&](double from, double to, int64_t frames, int64_t before = 0) {
        const Case at("from " + std::to_string(from) + " to " + std::to_string(to) + ", " + std::to_string(before) + " frames unheard");
        const Numbers got = numbers(player.run(frames), SampleType::F64);
        CHECK_SAME(int64_t(got.size()), frames);
        constexpr int64_t kLag = 4800; // the gentle beginning, and the fade behind a pause
        for (int64_t i = 0; i < frames; ++i) {
            CHECK(got[size_t(i)] <= may(from, to, before + i + 1) * (1.0 + 1e-9));
            CHECK(i < kLag || got[size_t(i)] >= may(from, to, before + i - kLag) * (1.0 - 1e-6));
        }
    };
    player.volume(1.0);
    climb(0.01, 1.0, kSecond * 5 / 2);
    CHECK(numbers(player.run(kSecond / 10), SampleType::F64) == Numbers(size_t(kSecond / 10), 0.5));
    CHECK(player.state().pure);

    player.volume(0.0);
    player.run(kSecond / 2);
    player.volume(0.05); // out of silence
    climb(0.0, 0.05, 2 * kSecond);

    // Muted it goes on, and comes back as loud as it would be by then.
    player.mute(true);
    player.run(kSecond / 10);
    player.volume(1.0);
    player.run(kSecond / 2);
    player.mute(false);
    climb(0.05, 1.0, kSecond, kSecond / 2);

    // While the player stands as well: with its output still running, and with none.
    for (const bool open : { true, false }) {
        player.volume(0.05);
        player.run(kSecond / 2);
        player.send(Kind::Pause);
        player.run(open ? kSecond : 5 * kSecond);
        CHECK_SAME(player.state().open, open);
        player.volume(1.0);
        player.run(kSecond / 2);
        player.send(Kind::Play);
        climb(0.05, 1.0, kSecond, kSecond / 2);
    }
    player.clean();
}

TEST(muted_whole_numbers_are_digital_silence)
{
    for (const uint32_t bits : { 16u, 24u }) {
        const Case at(std::to_string(bits) + " bit");
        Player player;
        player.track(makeWav(makeLoud(48000, 2, bits, 3 * kSecond)), 1);
        player.send(Kind::Play);
        player.run(kSecond / 2);
        player.mute(true);
        player.run(kSecond / 4);
        const Bytes got = player.run(kSecond);
        CHECK(std::all_of(got.begin(), got.end(), [](uint8_t byte) { return byte == 0; }));
        player.clean();
    }
}

TEST(playing_takes_a_small_part_of_one_core)
{
    // In stereo. More channels take as much more. The figures are for weak machines: a checked build is no measure.
    const bool counts = effort() < 100;
    const double seconds = counts ? 2.0 : 0.1;
    constexpr int64_t kPiece = Resampler::kMostFed;
    Random random(3);
    Numbers sound(size_t(kPiece) * 2), made(size_t(kPiece) * 2);
    for (double &value : sound)
        value = 1.6 * random.unit() - 0.8;
    const auto resampling = [&](uint32_t from, uint32_t to) {
        const auto filter = std::make_shared<const RateFilter>(from, to);
        double kept = 0;
        const double part = share(seconds, [&] {
            Resampler resampler(filter, 2);
            resampler.begin(0);
            for (int64_t fed = 0; fed < int64_t(seconds * from); fed += kPiece) {
                resampler.feed(sound.data(), kPiece);
                while (resampler.make(made.data(), kPiece) > 0)
                    kept += made[0];
            }
        });
        CHECK(std::isfinite(kept));
        return part;
    };
    const auto limiting = [&](double level) {
        Limiter limiter(48000, 2);
        std::vector<uint8_t> changed(size_t(kPiece), 0);
        double kept = 0;
        const double part = share(10 * seconds, [&] {
            for (int64_t done = 0; done < int64_t(10 * seconds * kSecond); done += kPiece) {
                for (size_t i = 0; i < made.size(); ++i)
                    made[i] = sound[i] * level;
                limiter.pass(made.data(), kPiece, changed.data(), nullptr);
                kept += made[0];
            }
        });
        CHECK(std::isfinite(kept));
        return part;
    };
    const double resting = limiting(1.0), working = limiting(2.0);
    note("the limiter, of one core: " + shown(resting, 3) + " % at rest, " + shown(working, 3) + " % at work");
    std::string told = "the resampler, of one core:";
    double usual = 0, heaviest = 0;
    constexpr std::pair<uint32_t, uint32_t> kPairs[] = {
        { 44100, 48000 }, { 48000, 44100 }, { 96000, 48000 }, { 192000, 48000 }, { 192000, 44100 }, { 44100, 192000 },
        { 44099, 48000 }, { 768000, 44100 }, { 44100, 768000 },
    };
    for (const auto &[from, to] : kPairs) {
        const double part = resampling(from, to);
        told += " " + named(from, to) + " " + shown(part, 2) + " %,";
        usual = usual == 0 ? part : usual;
        heaviest = std::max(heaviest, part);
    }
    // What the Visualizers will ask for: the finished sound once more as 32 bit floats.
    std::vector<float> ring(sound.size());
    double kept = 0;
    const double feed = share(100 * seconds, [&] {
        for (int64_t done = 0; done < int64_t(100 * seconds * 48000); done += kPiece) {
            for (size_t i = 0; i < ring.size(); ++i)
                ring[i] = float(sound[i] * 0.7);
            kept += double(ring[size_t(done) % ring.size()]);
        }
    });
    CHECK(std::isfinite(kept));
    // And everything together: a FLAC file on a shared device of another rate, at a volume below full.
    std::vector<Mark> marks;
    const Bytes song = makeFlac(makeSound(44100, 2, 16, int64_t(44100 * 10 * seconds)), marks);
    const double all = share(10 * seconds, [&] {
        Player player({ 48000, 2, 3, SampleType::F32, 32, false });
        player.volume(0.5);
        player.track(song, 1);
        player.send(Kind::Play);
        player.run(int64_t(kSecond * 10 * seconds));
        player.clean();
    });
    note(told + " a feed for the Visualizers " + shown(feed, 4) + " %; the whole player, a FLAC file at 44100 on 48000 Hz, "
         + shown(all, 2) + " %");
    CHECK(!counts || (usual < 5 && heaviest < 50 && feed < 1 && all < 20 && working < 5));
}

TEST(what_is_rounded_is_dithered)
{
    // A steady value between two steps of 16 bits. The error's mean is nothing and its strength is the same wherever the value
    // lies, and no sample's error knows of its neighbour's or the other channel's: noise, and nothing of the music.
    double mean = 0, weakest = 1, strongest = 0, alike = 0;
    for (const double part : { 0.0, 0.1, 0.25, 0.5, 0.77 }) {
        const Case at("between two steps at " + std::to_string(part));
        Player player;
        player.volume((10.0 + part) / 16384.0);
        player.track(makeWav(steady(2, 16, 16384, 3 * kSecond)), 1);
        player.send(Kind::Play);
        Numbers errors = numbers(player.run(2 * kSecond), SampleType::S16);
        double sum = 0, power = 0, beside = 0, across = 0;
        for (double &value : errors)
            value = value * 32768.0 - 10.0 - part;
        for (size_t i = 0; i < errors.size(); ++i) {
            CHECK(std::abs(errors[i]) <= 1.5);
            sum += errors[i];
            power += errors[i] * errors[i];
            beside += i >= 2 ? errors[i] * errors[i - 2] : 0.0;
            across += i % 2 ? errors[i] * errors[i - 1] : 0.0;
        }
        const auto count = double(errors.size());
        mean = std::max(mean, std::abs(sum / count));
        weakest = std::min(weakest, power / count);
        strongest = std::max(strongest, power / count);
        alike = std::max({ alike, std::abs(beside / count), std::abs(across / count * 2.0) });
        player.clean();
    }
    note("the error's mean is within " + shown(mean, 4) + " steps, its power " + shown(weakest, 4) + " to " + shown(strongest, 4)
         + " steps squared, alike to its neighbours by " + shown(alike, 4));
    CHECK(mean < 0.01);
    CHECK(weakest > 0.24 && strongest < 0.26); // a twelfth of rounding and two of dither
    CHECK(alike < 0.005);
}

TEST(only_what_does_not_fit_is_dithered)
{
    const auto played = [](const Bytes &song, const Format &output, bool pure) {
        Player player(output);
        player.track(song, 1);
        player.send(Kind::Play);
        const Numbers got = numbers(player.run(kSecond), output.type);
        CHECK_SAME(player.state().pure, pure);
        player.clean();
        return got;
    };
    const auto exact = [](const Numbers &got, const Sound &sound, bool narrowed = false) {
        for (size_t i = 0; i < got.size(); ++i) {
            const double was = std::ldexp(double(sound.samples[i]), 1 - int(sound.bits));
            CHECK_SAME(got[i], narrowed ? double(float(was)) : was);
        }
    };
    const Sound loud16 = makeLoud(48000, 2, 16, kSecond), loud24 = makeLoud(48000, 2, 24, kSecond);
    const Sound loud32 = makeLoud(48000, 2, 32, kSecond);
    exact(played(makeWav(loud16), stream(SampleType::S32, 2, 24), true), loud16);
    exact(played(makeWav(loud16), stream(SampleType::F32), true), loud16);
    exact(played(makeWav(loud24), stream(SampleType::F32), true), loud24);
    exact(played(makeWav(loud32), stream(SampleType::F64), true), loud32);
    exact(played(makeWav(loud32), stream(SampleType::F32), false), loud32, true); // rounded, 150 dB below the sound
    // Mono on two speakers is the same number twice.
    const Sound mono = makeLoud(48000, 1, 16, kSecond);
    const Numbers twice = played(makeWav(mono), stream(SampleType::S16), true);
    for (size_t i = 0; i < twice.size(); ++i)
        CHECK_SAME(twice[i], double(mono.samples[i / 2]) / 32768.0);

    // 24 bits on an output of 16: a quarter of a step is still there.
    double sum = 0;
    const Numbers got = played(makeWav(steady(2, 24, 1000 * 256 + 64, kSecond)), stream(SampleType::S16), false);
    for (const double value : got)
        sum += value * 32768.0;
    CHECK(std::abs(sum / double(got.size()) - 1000.25) < 0.01);
    CHECK(*std::min_element(got.begin(), got.end()) < *std::max_element(got.begin(), got.end()));

    // A steady value faded into itself: the fade computes, so it is dithered, and nothing before or behind it is.
    Player player;
    player.track(makeWav(steady(2, 16, 1000, 4 * kSecond)), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    player.send(Kind::Seek, 100000);
    const Numbers around = numbers(player.run(kSecond / 2), SampleType::S16);
    const int64_t begins = player.begins(1, 100000).sound - kSecond;
    int64_t moved = 0;
    for (int64_t i = 0; i < kSecond / 2; ++i) {
        const bool other = around[size_t(i) * 2] != 1000.0 / 32768.0;
        moved += other;
        CHECK(!other || (i >= begins && i < begins + 1440));
    }
    CHECK(moved > 200);
    CHECK(player.state().pure);
    player.clean();
}

TEST(floats_that_are_no_sound_cost_themselves_or_their_packet)
{
    // A WAV file's packets have 4096 frames.
    Random random(12);
    std::vector<float> clean;
    for (int64_t i = 0; i < 2 * 40000; ++i)
        clean.push_back(float(random.unit() - 0.5));
    const auto opened = [](const std::vector<float> &samples) {
        Reason reason;
        auto track = openTrack(floatWav(48000, 2, samples), reason);
        CHECK(track != nullptr);
        return track;
    };
    const Bytes whole = readOn(*opened(clean));
    CHECK_SAME(whole.size(), clean.size() * 4);

    // A few of them, two side by side, one at each end of the song: each is told, and what is around them stays. 200 is
    // far beyond full scale, and still sound.
    std::vector<float> few = clean;
    few[0] = few[2 * 5000 + 1] = -1000.0f;
    few[2 * 5001] = std::numeric_limits<float>::infinity();
    few[2 * 39999] = std::numeric_limits<float>::quiet_NaN();
    few[2 * 7000] = 200.0f;
    const auto track = opened(few);
    Bytes wanted(few.size() * 4);
    std::memcpy(wanted.data(), few.data(), wanted.size());
    checkBytes(readOn(*track), wanted, 8, "the file's own numbers");
    CHECK(!track->ending().failed());
    CHECK(track->gaps() == std::vector<Gap>({ { 0, 1, true }, { 5000, 2, true }, { 39999, 1, true } }));

    // Many in one packet: nothing of it is believed.
    std::vector<float> many = clean;
    for (size_t i = 0; i < 9; ++i)
        many[2 * (3 * 4096 + 50 * i)] = 1e10f;
    const auto other = opened(many);
    const Bytes got = readOn(*other);
    checkBridged(*other, got, whole);
    CHECK(other->gaps() == std::vector<Gap>({ { 3 * 4096, 4096, true } }));
    // It is the same when somebody jumps to it. Further in, a WAV file has no packets of its own: only what is wrong is
    // silent there.
    other->seek(3 * 4096);
    checkBytes(readOn(*other, 7, 4096), Bytes(size_t(4096 * 8)), 8, "the same packet once more");
    CHECK_SAME(other->gaps().size(), size_t(1));

    // All of them, as in a file that counts to 32768: there is no song.
    std::vector<float> all = clean;
    for (float &sample : all)
        sample *= 32768.0f;
    const auto none = opened(all);
    CHECK(readOn(*none).empty());
    CHECK(none->ending().fault == Fault::Damaged);
}

TEST(floats_that_are_no_numbers_are_silence)
{
    Random random(11);
    constexpr float kNone = std::numeric_limits<float>::quiet_NaN(), kEndless = std::numeric_limits<float>::infinity();
    std::vector<float> samples;
    Numbers clean;
    for (int64_t i = 0; i < 44100; ++i) {
        const float value = float(random.unit() - 0.5);
        const bool broken = i % 1000 == 500;
        samples.push_back(!broken ? value : i % 4000 == 500 ? kNone : i % 4000 == 1500 ? -kEndless : i % 4000 == 2500 ? 1e30f : 257.0f);
        clean.push_back(broken ? 0.0 : double(value));
    }
    const Bytes song = floatWav(44100, 1, samples);
    Player as;
    as.track(song, 1);
    as.send(Kind::Play);
    CHECK(numbers(as.run(44100), SampleType::F32) == clean);
    Player other(stream(SampleType::F64, 1));
    other.track(song, 1);
    other.send(Kind::Play);
    CHECK(numbers(other.run(kSecond), SampleType::F64) == resampled(std::make_shared<const RateFilter>(44100, 48000), clean));
    as.clean();
    other.clean();
}
