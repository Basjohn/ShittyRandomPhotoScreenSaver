// What happens to the numbers between the file and the output: another rate, other speakers, the volume, the last rounding.
// The figures the design page promises are measured here, against tones that are computed and not against another library.
#include <bit>
#include <chrono>
#include <complex>
#include <limits>

#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr double kTurn = 6.283185307179586;
constexpr double kInaudible = 3.1622776601683795e-8; // -150 dB of full scale
constexpr int64_t kSecond = 48000;

using Numbers = std::vector<double>;
using Filter = std::shared_ptr<const RateFilter>;

double decibels(double value) { return 20.0 * std::log10(std::max(value, 1e-30)); }

std::string shown(double value, int digits = 1)
{
    std::ostringstream out;
    out.setf(std::ios::fixed);
    out.precision(digits);
    out << value;
    return out.str();
}

std::string named(uint32_t from, uint32_t to) { return std::to_string(from) + " to " + std::to_string(to) + " Hz"; }

// The usual rates in both directions, far apart ones, and those of old and odd machines, whose filters share their rows.
constexpr std::pair<uint32_t, uint32_t> kRates[] = {
    { 44100, 48000 }, { 48000, 44100 }, { 88200, 48000 }, { 96000, 44100 }, { 96000, 48000 }, { 192000, 48000 },
    { 192000, 44100 }, { 44100, 96000 }, { 44100, 192000 }, { 48000, 192000 }, { 22050, 48000 }, { 8000, 48000 },
    { 47952, 44100 }, { 44056, 48000 }, { 44099, 48000 }, { 48000, 44101 },
};

Numbers tone(double frequency, uint32_t rate, int64_t frames)
{
    Numbers out(static_cast<size_t>(frames));
    for (int64_t i = 0; i < frames; ++i)
        out[size_t(i)] = std::sin(kTurn * frequency * double(i) / double(rate));
    return out;
}

// All of a sound at the other rate, fed and taken in pieces of changing size.
Numbers resampled(const Filter &filter, const Numbers &sound, uint32_t channels = 1, int64_t before = 0, uint64_t seed = 1)
{
    Random random(seed);
    Resampler resampler(filter, channels);
    resampler.begin(before);
    const auto frames = int64_t(sound.size() / channels);
    Numbers out;
    for (int64_t fed = 0;;) {
        const int64_t wanted = 1 + random.below(700);
        const size_t had = out.size();
        out.resize(had + size_t(wanted) * channels);
        const int64_t made = resampler.make(out.data() + had, wanted);
        out.resize(had + size_t(made) * channels);
        if (made == wanted)
            continue;
        if (resampler.finished())
            return out;
        const int64_t piece = std::min(1 + random.below(Resampler::kMostFed), frames - fed);
        const int64_t promised = resampler.ready(piece, piece == 0);
        if (piece > 0)
            resampler.feed(sound.data() + size_t(fed) * channels, piece);
        else
            resampler.finish();
        fed += piece;
        CHECK_SAME(resampler.ready(), promised); // the mixer relies on it
    }
}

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

void transform(std::vector<std::complex<double>> &values)
{
    const size_t n = values.size();
    if (n < 2)
        return;
    std::vector<std::complex<double>> even(n / 2), odd(n / 2);
    for (size_t i = 0; i < n / 2; ++i)
        even[i] = values[2 * i], odd[i] = values[2 * i + 1];
    transform(even);
    transform(odd);
    for (size_t i = 0; i < n / 2; ++i) {
        const std::complex<double> turned = std::polar(1.0, -kTurn * double(i) / double(n)) * odd[i];
        values[i] = even[i] + turned;
        values[i + n / 2] = even[i] - turned;
    }
}

Bytes floatWav(uint32_t rate, uint32_t channels, const std::vector<float> &samples)
{
    Writer out;
    const size_t bytes = samples.size() * 4;
    out.text("RIFF").le(36 + bytes, 4).text("WAVEfmt ").le(16, 4).le(3, 2).le(channels, 2).le(rate, 4);
    out.le(uint64_t(rate) * channels * 4, 4).le(channels * 4, 2).le(32, 2).text("data").le(bytes, 4);
    for (const float sample : samples)
        out.le(std::bit_cast<uint32_t>(sample), 4);
    return out.data;
}

Sound steady(uint32_t channels, uint32_t bits, int32_t value, int64_t frames)
{
    return { 48000, channels, bits, std::vector<int32_t>(size_t(frames) * channels, value) };
}

Numbers numbers(const Bytes &data, SampleType type)
{
    Numbers out(data.size() / sampleBytes(type));
    for (size_t i = 0; i < out.size(); ++i)
        out[i] = valueAt(data, type, i);
    return out;
}

Format stream(SampleType type, uint32_t channels = 2, uint32_t bits = 0)
{
    return { 48000, channels, usualLayout(channels), type, bits ? bits : sampleBytes(type) * 8, false };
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
        const Sound first = makeLoud(48000, 2, 16, 3 * kSecond), second = makeSound(rate, 1, 24, frames);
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

    constexpr size_t n = 65536;
    CHECK(got.size() >= n);
    std::vector<std::complex<double>> values(n);
    double whole = 0;
    for (size_t i = 0; i < n; ++i) {
        const double t = double(i) / double(n), window = std::pow(0.42 - 0.5 * std::cos(kTurn * t) + 0.08 * std::cos(2.0 * kTurn * t), 2.0);
        values[i] = got[i] * window;
        whole += window;
    }
    transform(values);
    double beside = 0;
    for (size_t i = 1; i < n / 2; ++i)
        if (std::abs(double(i) * 48000.0 / double(n) - 1000.0) > 500.0)
            beside += std::norm(values[i] / whole * 2.0 / 0.5);
    const double figure = decibels(std::sqrt(beside));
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
    player.volume(1.0);
    follow(0.125, 0.5);
    CHECK(player.state().pure);
    player.volume(0.3);
    follow(0.5, 0.5 * 0.3);
    player.mute(true);
    follow(0.5 * 0.3, 0.0);
    player.volume(0.8);
    CHECK(numbers(player.run(kSecond / 10), SampleType::F64) == Numbers(size_t(kSecond / 10), 0.0));
    CHECK(player.state().muted);
    CHECK_SAME(player.state().volume, 0.8);
    player.mute(false);
    follow(0.0, 0.4);

    for (const double wrong : { 1.001, -0.001, std::numeric_limits<double>::quiet_NaN() }) {
        player.volume(wrong);
        player.settle();
        CHECK(player.state().results.back().kind == Result::Kind::Refused);
    }
    CHECK_SAME(player.state().volume, 0.8);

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

// The share of one core that something takes which makes so many seconds of sound, in percent, the best of three.
template <typename Work>
double share(double seconds, Work work)
{
    double best = 1e9;
    for (int i = 0; i < 3; ++i) {
        const auto began = std::chrono::steady_clock::now();
        work();
        best = std::min(best, std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count());
    }
    return 100.0 * best / seconds;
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
    CHECK(!counts || (usual < 5 && heaviest < 50 && feed < 1 && all < 20));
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

TEST(floats_that_are_no_numbers_are_silence)
{
    Random random(11);
    constexpr float kNone = std::numeric_limits<float>::quiet_NaN(), kEndless = std::numeric_limits<float>::infinity();
    std::vector<float> samples;
    Numbers clean;
    for (int64_t i = 0; i < 44100; ++i) {
        const float value = float(2.6 * random.unit() - 1.3); // above full scale is no fault of a float
        const bool broken = i % 1000 == 500;
        samples.push_back(!broken ? value : i % 3000 == 500 ? kNone : i % 3000 == 1500 ? -kEndless : 1e30f);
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
