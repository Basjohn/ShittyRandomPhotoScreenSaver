// The equalizer: its curve is the analog one at every rate, a change of it is heard as if it had always been so, and nothing
// that is sent to it can harm the sound.
#include <limits>

#include "../src/engine/finish.h"
#include "../src/sound/equalizer.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000, kFade = 1440;
constexpr double kRounded = 2.5e-7; // of two sounds in 32 bit floats
constexpr double kNotANumber = std::numeric_limits<double>::quiet_NaN(), kNoEnd = std::numeric_limits<double>::infinity();

using Kind_ = Band::Kind;

Band bell(double frequency, double gain, double width) { return { Kind_::Bell, frequency, gain, width }; }
Band low(double frequency, double gain, double width) { return { Kind_::LowShelf, frequency, gain, width }; }
Band high(double frequency, double gain, double width) { return { Kind_::HighShelf, frequency, gain, width }; }

// What the analog filter does to a tone, in dB, from its book formula and not from the core's.
double analog(const Band &band, double frequency)
{
    using Complex = std::complex<double>;
    const Complex s(0.0, frequency / band.frequency);
    const double a = std::pow(10.0, band.gain / 40.0), q = 1.0 / (2.0 * std::sinh(std::log(2.0) / 2.0 * band.width));
    Complex is;
    switch (band.kind) {
    case Kind_::Bell: is = (s * s + s * (a / q) + 1.0) / (s * s + s / (a * q) + 1.0); break;
    case Kind_::LowShelf: is = a * (s * s + s * (std::sqrt(a) / q) + a) / (a * s * s + s * (std::sqrt(a) / q) + 1.0); break;
    case Kind_::HighShelf: is = a * (a * s * s + s * (std::sqrt(a) / q) + 1.0) / (s * s + s * (std::sqrt(a) / q) + a); break;
    }
    return decibels(std::abs(is));
}

std::vector<double> someSliders(size_t count, uint64_t seed, double most = 12.0)
{
    Random random(seed);
    std::vector<double> all;
    for (size_t i = 0; i < count; ++i)
        all.push_back((2.0 * random.unit() - 1.0) * most);
    return all;
}

// Up and down in turn: the hardest there is.
std::vector<double> inTurn(size_t count, double most)
{
    std::vector<double> all;
    for (size_t i = 0; i < count; ++i)
        all.push_back(i % 2 ? -most : most);
    return all;
}

Curve drawn(const Equalizing &wish)
{
    Curve curve;
    if (const Reason reason = curve.draw(wish); reason.failed())
        fail("curve", 0, reason.text);
    return curve;
}

Wishes with(const Equalizing &wish)
{
    Wishes wishes;
    wishes.equalizer = wish;
    return wishes;
}

// All of a sound through it, in pieces of changing size.
Numbers through(const Equalizer &equalizer, Numbers sound, uint32_t channels = 1, uint64_t seed = 1)
{
    Random random(seed);
    Numbers memory(equalizer.remembers(channels), 0.0);
    const auto frames = int64_t(sound.size() / channels);
    for (int64_t done = 0; done < frames;) {
        const int64_t count = std::min(1 + random.below(3000), frames - done);
        equalizer.pass(memory.data(), sound.data() + size_t(done) * channels, count, channels);
        done += count;
    }
    return sound;
}

std::vector<std::complex<double>> spectrum(const Numbers &sound, size_t n)
{
    std::vector<std::complex<double>> values(n);
    for (size_t i = 0; i < std::min(n, sound.size()); ++i)
        values[i] = sound[i];
    transform(values);
    return values;
}

// Strong low tones, one in the middle, one high, and noise, in stereo. Quiet enough that nothing reaches full scale.
std::vector<float> music(uint32_t rate, double seconds, double level = 0.05)
{
    std::vector<float> all;
    Random random(8);
    for (int64_t i = 0; i < int64_t(seconds * rate); ++i)
        for (int c = 0; c < 2; ++c) {
            const double t = double(i) / double(rate);
            const double sum = std::sin(kTurn * 30.0 * t + c) + 0.5 * std::sin(kTurn * 47.0 * t) + 0.3 * std::sin(kTurn * 1000.0 * t)
                + 0.2 * std::sin(kTurn * 9000.0 * t) + 0.2 * (2.0 * random.unit() - 1.0);
            all.push_back(float(level * sum));
        }
    return all;
}

Numbers heard(Player &player, int64_t frames) { return numbers(player.run(frames), SampleType::F32); }

// The song played from its start with one wish.
Numbers played(const Bytes &song, const Equalizing &wish, int64_t frames, const Format &fixed = stream(SampleType::F32))
{
    Player player(fixed);
    player.sound(with(wish));
    player.track(song, 1);
    player.send(Kind::Play);
    const Numbers got = heard(player, frames);
    CHECK_SAME(player.state().stalls, uint64_t(0));
    CHECK_SAME(player.state().limited, uint64_t(0));
    player.clean();
    return got;
}

// The furthest that two sounds in stereo are apart in the frames [first, last).
double apart(const Numbers &one, const Numbers &two, int64_t first, int64_t last)
{
    CHECK(int64_t(one.size()) >= last * 2 && int64_t(two.size()) >= last * 2 && first < last);
    double most = 0;
    for (size_t i = size_t(first) * 2; i < size_t(last) * 2; ++i)
        most = larger(most, std::abs(one[i] - two[i]));
    return most;
}

// The first frame from which on they are not the same.
int64_t parted(const Numbers &one, const Numbers &two)
{
    size_t i = 0;
    while (i < std::min(one.size(), two.size()) && one[i] == two[i])
        ++i;
    return int64_t(i / 2);
}

const Equalizing kLowBoost { {}, { bell(30.0, 12.0, 1.0) }, {} };
Equalizing manySliders() { return { someSliders(31, 5), { low(80.0, 6.0, 2.0) }, {} }; }

} // namespace

TEST(the_sliders_show_what_the_curve_does)
{
    double worst = 0, over = 0;
    for (const size_t count : { size_t(10), size_t(15), size_t(31) })
        for (int kind = 0; kind < 12; ++kind) {
            const Case at(std::to_string(count) + " sliders, kind " + std::to_string(kind));
            const std::vector<double> sliders = kind == 0 ? inTurn(count, 15.0) : kind == 1 ? std::vector<double>(count, 12.0)
                : kind == 2 ? std::vector<double>(count, -15.0) : someSliders(count, uint64_t(kind));
            const Curve curve = drawn({ sliders, {}, {} });
            for (size_t i = 0; i < count; ++i)
                worst = larger(worst, std::abs(curve.at(Curve::slider(i, count)) - sliders[i]));
            double highest = 0;
            for (double frequency = 1.0; frequency < 24000.0; frequency *= 1.0005)
                highest = larger(highest, curve.at(frequency));
            CHECK(curve.highest() >= highest - 1e-6 && curve.highest() <= highest + 1e-3);
            CHECK_SAME(curve.pregain(), 0.0 - curve.highest());
            for (size_t i = 0; i + 1 < count; ++i) // between two of them it does not go far beyond both
                for (double part = 0.1; part < 1.0; part += 0.1) {
                    const double there = curve.at(Curve::slider(i, count) * std::pow(Curve::slider(i + 1, count) / Curve::slider(i, count), part));
                    over = larger(over, std::max(there - std::max(sliders[i], sliders[i + 1]), std::min(sliders[i], sliders[i + 1]) - there));
                }
        }
    note("the curve is at most " + shown(worst, 9) + " dB beside a slider's value, and goes at most " + shown(over, 2)
         + " dB beyond two that lie side by side");
    CHECK(worst < 1e-6);
    CHECK(over < 2.0);
    CHECK_SAME(int(std::lround(Curve::slider(0, 10))), 32);
    CHECK_SAME(int(std::lround(Curve::slider(9, 10))), 15849);
    CHECK_SAME(int(std::lround(Curve::slider(0, 31))), 20);
    CHECK_SAME(int(std::lround(Curve::slider(30, 31))), 19953);

    CHECK_SAME(drawn({ {}, { bell(100.0, 6.0, 1.0) }, -2.5 }).pregain(), -2.5); // one's own number holds
    CHECK(std::abs(drawn({ {}, { bell(100.0, 6.0, 1.0) }, {} }).pregain() + 6.0) < 1e-9);
    CHECK_SAME(drawn({ {}, { bell(100.0, -6.0, 1.0) }, {} }).pregain(), 0.0);
    for (const Equalizing &nothing : { Equalizing {}, Equalizing { std::vector<double>(31, 0.0), {}, {} },
                                       Equalizing { {}, { bell(100.0, 0.0, 1.0), high(5000.0, 0.0, 2.0) }, 0.0 } })
        CHECK(drawn(nothing).flat());
    CHECK(!drawn({ {}, {}, -3.0 }).flat());
}

TEST(the_curve_that_is_heard_is_the_analog_one_up_to_20_khz)
{
    const std::vector<std::pair<std::string, Equalizing>> wishes {
        { "10 sliders in turn", { inTurn(10, 12.0), {}, {} } },
        { "15 sliders", { someSliders(15, 3), {}, {} } },
        { "31 sliders in turn", { inTurn(31, 12.0), {}, {} } },
        { "31 sliders all up", { std::vector<double>(31, 12.0), {}, {} } },
        { "bells and shelves", { {}, { bell(16000.0, 12.0, 1.0), bell(30.0, 12.0, 1.0), low(100.0, -9.0, 2.0), high(10000.0, 12.0, 2.0),
                                       bell(3000.0, -18.0, 0.2) }, {} } },
        { "bells and shelves far up", { {}, { high(16000.0, -12.0, 1.9), bell(19000.0, 12.0, 0.5), bell(12000.0, -6.0, 3.0),
                                              low(40.0, 10.0, 3.0), bell(22000.0, 9.0, 0.4) }, {} } },
    };
    std::string told;
    double worst = 0;
    for (const uint32_t rate : { 44100u, 48000u, 96000u, 192000u }) {
        double furthest = 0;
        std::string where;
        size_t longest = 0;
        for (const auto &[name, wish] : wishes) {
            const Case at(name + " at " + std::to_string(rate));
            const Curve curve = drawn(wish);
            const Equalizer equalizer(curve, rate);
            longest = std::max(longest, equalizer.length());
            const size_t n = size_t(131072) * (rate > 50000 ? rate / 48000 : 1);
            Numbers impulse(n);
            impulse[0] = 1.0;
            const auto got = spectrum(through(equalizer, impulse), n);
            for (size_t i = 1; i < n / 2; ++i) {
                const double frequency = double(i) * rate / double(n);
                if (frequency < 15.0 || frequency > 20000.0)
                    continue;
                double wanted = curve.pregain();
                for (const Band &band : wish.bands)
                    wanted += analog(band, frequency);
                if (!wish.sliders.empty())
                    wanted += curve.at(frequency);
                const double off = std::abs(decibels(std::abs(got[i])) - wanted);
                CHECK(std::isfinite(off));
                if (off > furthest)
                    furthest = off, where = name + ", " + shown(frequency, 0) + " Hz";
            }
        }
        told += (told.empty() ? "" : "; ") + std::to_string(rate) + ": " + shown(furthest, 4) + " dB (" + where + ", at most "
            + std::to_string(longest) + " numbers in the short filter)";
        worst = larger(worst, furthest);
    }
    note("furthest from the analog curve, 15 Hz to 20 kHz: " + told);
    CHECK(worst < 0.01);
}

TEST(a_sweep_through_the_whole_player_measures_the_analog_curve)
{
    Equalizing wish { someSliders(31, 4), { bell(16000.0, 9.0, 1.0), low(60.0, 8.0, 2.0) }, {} };
    const Curve curve = drawn(wish);
    std::string told;
    for (const uint32_t rate : { 44100u, 48000u, 96000u, 192000u }) {
        const Case at(std::to_string(rate));
        const size_t n = size_t(131072) * (rate > 50000 ? rate / 48000 : 1);
        const double seconds = double(n) / rate, sweeps = 0.6 * seconds, reach = std::log(21000.0 / 15.0);
        std::vector<float> sound(n);
        for (size_t i = 0; i < n; ++i) {
            const double t = double(i) / rate, edge = std::clamp(std::min(t, sweeps - t) / 0.02, 0.0, 1.0);
            sound[i] = float(0.3 * edge * std::sin(kTurn * 15.0 * sweeps / reach * (std::exp(t / sweeps * reach) - 1.0)));
        }
        Player player;
        player.sound(with(wish));
        player.track(floatWav(rate, 1, sound), 1);
        player.send(Kind::Play);
        const auto got = spectrum(heard(player, int64_t(n)), n), was = spectrum(Numbers(sound.begin(), sound.end()), n);
        CHECK(player.state().equalized && !player.state().pure);
        CHECK_SAME(player.state().limited, uint64_t(0));
        CHECK_SAME(player.output.format().rate, rate);
        double furthest = 0;
        for (size_t i = 1; i < n / 2; ++i)
            if (const double frequency = double(i) * rate / double(n); frequency > 25.0 && frequency < 20000.0)
                furthest = larger(furthest, std::abs(decibels(std::abs(got[i] / was[i])) - curve.at(frequency) - curve.pregain()));
        told += (told.empty() ? "" : ", ") + std::to_string(rate) + ": " + shown(furthest, 4) + " dB";
        CHECK(furthest < 0.02);
        player.clean();
    }
    note("furthest from the analog curve in a sweep from 25 Hz to 20 kHz: " + told);
}

TEST(the_same_numbers_come_out_however_they_are_cut_and_every_channel_is_its_own)
{
    const Equalizer equalizer(drawn(manySliders()), 48000);
    for (const uint32_t channels : { 1u, 2u, 3u, 8u }) {
        const Case at(std::to_string(channels) + " channels");
        Random random(channels);
        Numbers sound;
        for (size_t i = 0; i < 9000 * size_t(channels); ++i)
            sound.push_back(2.0 * random.unit() - 1.0);
        const Numbers whole = through(equalizer, sound, channels);
        CHECK(through(equalizer, sound, channels, 2) == whole);
        for (uint32_t c = 0; c < channels; ++c) {
            Numbers one, is;
            for (size_t i = c; i < sound.size(); i += channels)
                one.push_back(sound[i]), is.push_back(whole[i]);
            CHECK(through(equalizer, one, 1, 3) == is);
        }
    }
}

TEST(a_new_curve_sounds_as_if_it_had_always_been_there)
{
    // A strong boost at 30 Hz needs a third of a second until it is there. Nobody hears it come.
    const Bytes song = floatWav(48000, 2, music(48000, 6.0));
    const Equalizing flat {};
    const std::vector<std::pair<std::string, Equalizing>> wishes { { "flat", flat }, { "30 Hz", kLowBoost }, { "31 sliders", manySliders() } };
    double worst = 0;
    int64_t longest = 0;
    for (const auto &[before, was] : wishes)
        for (const auto &[after, wish] : wishes) {
            if (before == after)
                continue;
            const Case at("from " + before + " to " + after);
            const Numbers old = played(song, was, 5 * kSecond), wanted = played(song, wish, 5 * kSecond);
            Player player(stream(SampleType::F32));
            player.sound(with(was));
            player.track(song, 1);
            player.send(Kind::Play);
            Numbers got = heard(player, 3 * kSecond);
            player.sound(with(wish));
            const Numbers rest = heard(player, 2 * kSecond);
            got.insert(got.end(), rest.begin(), rest.end());
            const int64_t begins = parted(got, old);
            CHECK(begins >= 3 * kSecond && begins < 3 * kSecond + kSecond / 10);
            longest = std::max(longest, begins - 3 * kSecond);
            worst = larger(worst, apart(got, wanted, begins + kFade, 5 * kSecond));
            for (int64_t i = begins; i < begins + kFade; ++i) // in between it is something between the two
                for (size_t c = 0; c < 2; ++c) {
                    const size_t k = size_t(i) * 2 + c;
                    CHECK(got[k] >= std::min(old[k], wanted[k]) - kRounded && got[k] <= std::max(old[k], wanted[k]) + kRounded);
                }
            if (wish == flat)
                CHECK(player.state().pure && parted(Numbers(rest.rbegin(), rest.rend()), Numbers(wanted.rbegin(), wanted.rend())) >= kSecond);
            CHECK_SAME(player.state().stalls, uint64_t(0));
            CHECK_SAME(player.state().equalized, wish != flat);
            player.clean();
        }
    note("behind the fade a changed curve is at most " + shown(decibels(worst)) + " dB away from one that was there from the start; it begins "
         + shown(1000.0 * double(longest) / double(kSecond), 0) + " ms after the wish at the latest");
    CHECK(worst < kRounded);
}

TEST(a_slider_that_is_dragged_is_heard_all_the_way_and_never_roughly)
{
    // One of 31 sliders goes from -12 to 12 dB in a second, in a hundred steps, over a tone that it moves. The gain before
    // the curve stands still, so the tone's level is what the slider says. In the middle of it one song goes over into the
    // next, and the tone goes on.
    std::vector<float> samples;
    for (int64_t i = 0; i < 6 * kSecond; ++i)
        samples.insert(samples.end(), 2, float(0.1 * std::sin(kTurn * 1000.0 * double(i) / double(kSecond))));
    const Bytes song = floatWav(48000, 2, samples);
    const auto cut = samples.begin() + 3 * kSecond;
    const auto at = [](double gain) {
        Equalizing wish { std::vector<double>(31, 0.0), {}, -12.0 };
        wish.sliders[0] = 6.0; // it is never flat
        wish.sliders[17] = gain;
        return wish;
    };
    const auto step = [](int i) { return -12.0 + 24.0 * double(i) / 100.0; };
    Player player(stream(SampleType::F32));
    player.sound(with(at(step(0))));
    player.track(floatWav(48000, 2, { samples.begin(), cut }), 1);
    player.next(floatWav(48000, 2, { cut, samples.end() }), 2, 1);
    player.send(Kind::Play);
    Numbers got = heard(player, kSecond);
    for (int i = 1; i <= 100; ++i) {
        player.sound(with(at(step(i))));
        const Numbers more = heard(player, kSecond / 100);
        got.insert(got.end(), more.begin(), more.end());
        if (i == 70) // the engine hears of the next song while the hand still moves
            CHECK(player.state().track == 2 && ended(player.state()) == std::vector<uint64_t> { 1 });
    }
    const Numbers more = heard(player, 3 * kSecond);
    got.insert(got.end(), more.begin(), more.end());
    CHECK_SAME(player.state().stalls, uint64_t(0));
    CHECK_SAME(player.output.opened(), 1u);
    player.clean();

    double behind = 0;
    for (int i = 5; i < 100; ++i) { // the tone's level in every hundredth of a second
        double power = 0;
        for (int64_t k = 0; k < kSecond / 100; ++k)
            power += std::pow(got[size_t(kSecond + i * kSecond / 100 + k) * 2], 2.0);
        const double level = 10.0 * std::log10(power / double(kSecond / 100) * 2.0) + 20.0 + 12.0;
        behind = larger(behind, (step(i) - level) / 24.0);
        CHECK(level <= step(i) + 0.05);
    }
    Numbers left;
    for (size_t i = 0; i < got.size(); i += 2)
        left.push_back(got[i]);
    const double rough = addedToTone(left, size_t(kSecond * 3 / 4), 1000.0, 48000, 400.0);
    note("a dragged slider is heard at most " + shown(1000.0 * behind, 0) + " ms later, and what it adds to a tone is " + shown(rough) + " dB");
    CHECK(behind < 0.12);
    CHECK(rough < -70.0);
    const Numbers wanted = played(song, at(step(100)), 5 * kSecond);
    CHECK(apart(got, wanted, 2 * kSecond + kSecond / 5, 5 * kSecond) < kRounded); // and the last one holds
}

TEST(a_curve_that_is_changed_in_a_pause_is_there_when_it_goes_on)
{
    const Bytes song = floatWav(48000, 2, music(48000, 6.0));
    const Numbers wanted = played(song, manySliders(), 5 * kSecond);
    for (const bool released : { false, true }) { // in a long one the output is let go
        const Case at(released ? "output let go" : "output running");
        Player player(stream(SampleType::F32));
        player.sound(with(kLowBoost));
        player.track(song, 1);
        player.send(Kind::Play);
        heard(player, 2 * kSecond);
        player.send(Kind::Pause);
        heard(player, released ? 4 * kSecond : kSecond / 2);
        CHECK_SAME(player.output.running(), !released);
        for (int i = 0; i < 20; ++i) {
            player.sound(with({ someSliders(15, uint64_t(i)), {}, {} }));
            if (i % 3)
                heard(player, kSecond / 100);
        }
        player.sound(with(manySliders()));
        heard(player, kSecond / 10);
        player.send(Kind::Play);
        const Numbers got = heard(player, kSecond);
        const int64_t place = 2 * kSecond + kFade; // where it stood, behind the pause's own fade
        CHECK(apart(got, Numbers(wanted.begin() + place * 2, wanted.end()), kFade, kSecond) < kRounded);
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
    }
}

TEST(nothing_begins_anew_at_a_join_or_in_the_middle_of_a_song)
{
    // The song in one piece, in two halves joined without a gap, paused on the way, and begun in its middle, in a stream of
    // its own rate and of another one.
    for (const uint32_t rate : { 48000u, 44100u }) {
        const Case at("a song at " + std::to_string(rate));
        const std::vector<float> whole = music(rate, 6.0);
        const Bytes song = floatWav(rate, 2, whole);
        const Equalizing wish { someSliders(10, 5), { low(80.0, 6.0, 2.0) }, {} };
        CHECK(Equalizer(drawn(wish), 48000).warmth() % 160 != 0); // it does not begin where both rates meet
        const Numbers wanted = played(song, wish, 5 * kSecond);
        const auto cut = whole.begin() + 2 * int64_t(rate) * 2 + 2 * 1234;
        const auto start = [&](Player &player, const Bytes &file) {
            player.sound(with(wish));
            player.track(file, 1);
        };
        {
            Player player(stream(SampleType::F32));
            start(player, floatWav(rate, 2, { whole.begin(), cut }));
            player.next(floatWav(rate, 2, { cut, whole.end() }), 2, 1);
            player.send(Kind::Play);
            CHECK(heard(player, 5 * kSecond) == wanted);
            CHECK_SAME(player.output.opened(), 1u);
            player.clean();
        }
        {
            Player player(stream(SampleType::F32));
            start(player, song);
            player.send(Kind::Play);
            heard(player, kSecond);
            player.send(Kind::Pause);
            heard(player, kSecond / 2);
            player.send(Kind::Play);
            const Numbers got = heard(player, kSecond);
            const Numbers rest(wanted.begin() + (kSecond + 2 * kFade) * 2, wanted.begin() + (2 * kSecond + kFade) * 2);
            CHECK(Numbers(got.begin() + kFade * 2, got.end()) == rest);
            player.clean();
        }
        double worst = 0;
        for (const int64_t turns : { 1, 90, 200, 451 }) { // 147 frames of the one rate are 160 of the other
            const Case place(std::to_string(turns) + " turns in");
            Player player(stream(SampleType::F32));
            start(player, song);
            player.send(Kind::Play);
            heard(player, kSecond);
            player.send(Kind::Seek, turns * (rate == 48000 ? 160 : 147));
            const Numbers got = heard(player, kSecond);
            const int64_t begins = player.begins(1, turns * (rate == 48000 ? 160 : 147)).sound - kSecond;
            CHECK(begins >= 0 && begins < kSecond / 10);
            const Numbers from(wanted.begin() + turns * 160 * 2, wanted.end());
            worst = larger(worst, apart(Numbers(got.begin() + begins * 2, got.end()), from, kFade, kSecond - begins));
            player.clean();
        }
        note("behind a jump in a song at " + std::to_string(rate) + " Hz the sound is at most " + shown(decibels(worst)) + " dB away from the "
             "uninterrupted one");
        CHECK(worst < kRounded);
    }
}

TEST(a_song_of_several_parts_goes_through_one_equalizer)
{
    const auto make = [](uint32_t rate, uint32_t channels, uint32_t blocks, uint64_t seed) {
        Sound sound = makeLoud(rate, channels, 16, int64_t(blocks) * 4096, seed);
        for (int32_t &sample : sound.samples)
            sample /= 8;
        return sound;
    };
    const std::vector<Sound> parts { make(32000, 2, 10, 1), make(48000, 2, 13, 3), make(44100, 1, 9, 4) };
    const auto play = [&](bool odd) {
        Player player(stream(SampleType::F32));
        player.sound(with(manySliders()));
        if (odd) {
            player.track(makeChangingFlac(parts), 1);
        } else {
            for (size_t i = 0; i < parts.size(); ++i)
                i ? player.next(makeWav(parts[i]), i + 1, i, true) : player.track(makeWav(parts[i]), 1);
        }
        player.send(Kind::Play);
        const Bytes got = player.run(4 * kSecond);
        CHECK_SAME(player.output.opened(), 1u);
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
        return got;
    };
    const Bytes got = play(true);
    checkBytes(got, play(false), 8, "the song in one file");
    // What the equalizer gets is one sound: the same that comes out without it.
    Player plain(stream(SampleType::F32));
    plain.track(makeChangingFlac(parts), 1);
    plain.send(Kind::Play);
    const Numbers wanted = through(Equalizer(drawn(manySliders()), 48000), heard(plain, 4 * kSecond), 2);
    int64_t ends = 0; // of all parts, in the stream's frames
    for (const Sound &one : parts)
        ends += one.frames() * kSecond / one.rate;
    CHECK(ends < 4 * kSecond);
    CHECK(apart(numbers(got, SampleType::F32), wanted, 0, ends - kSecond / 50) < kRounded);
}

TEST(what_rings_on_behind_the_last_song_goes_to_nothing)
{
    // A low tone, raised by 12 dB, that the song breaks off. The file ends there, and so does the sound, but not at once.
    std::vector<float> samples;
    for (int64_t i = 0; i < 2 * kSecond; ++i)
        samples.insert(samples.end(), 2, float(i < 2 * kSecond - 400 ? 0.2 * std::sin(kTurn * 30.0 * double(i) / double(kSecond)) : 0.0));
    const Equalizing wish { {}, { bell(30.0, 12.0, 1.0) }, 0.0 };
    const Numbers got = played(floatWav(48000, 2, samples), wish, 2 * kSecond + kSecond / 4);
    const Numbers wanted = through(Equalizer(drawn(wish), 48000), Numbers(samples.begin(), samples.end()), 2);
    const int64_t ahead = Limiter(48000, 2).ahead(), end = 2 * kSecond;
    CHECK(apart(got, wanted, 0, end - ahead) < kRounded);
    CHECK(std::abs(wanted[size_t(end - 1) * 2]) > 0.02);
    double step = 0;
    for (int64_t i = end - ahead; i <= end; ++i)
        step = larger(step, std::abs(got[size_t(i) * 2] - got[size_t(i - 1) * 2]));
    CHECK(step < 1.5 * std::abs(wanted[size_t(end - ahead) * 2]) / double(ahead) + 0.001);
    CHECK_SAME(got[size_t(end) * 2], 0.0);
}

TEST(another_rate_of_the_output_gets_filters_of_its_own)
{
    const Bytes first = floatWav(44100, 2, music(44100, 1.0)), second = floatWav(96000, 2, music(96000, 3.0));
    const Numbers wanted = played(second, manySliders(), 96000, {});
    Player player;
    player.sound(with(manySliders()));
    player.track(first, 1);
    player.send(Kind::Play);
    player.run(44100 / 2);
    player.track(second, 2);
    player.run(44100 / 4); // the old stream fades and is closed, and the new one begins
    const Numbers got = heard(player, 96000);
    CHECK_SAME(player.output.opened(), 2u);
    CHECK_SAME(player.output.format().rate, 96000u);
    const Segment now = player.begins(2, 0);
    const State state = player.state();
    const int64_t reached = state.where(state.clock.at(player.output.now())).frame - 96000; // of the song, when `got` begins
    CHECK(now.sound == 0 && reached >= 0 && reached < 96000 / 4);
    const Numbers from(wanted.begin() + reached * 2, wanted.end());
    CHECK_SAME(apart(got, from, 0, 96000 - reached), 0.0);
    player.clean();
}

TEST(a_flat_equalizer_is_none)
{
    const Sound sound = makeLoud(48000, 2, 16, 4 * kSecond);
    const Bytes whole = sound.stored();
    for (const Equalizing &nothing : { Equalizing {}, Equalizing { std::vector<double>(10, 0.0), {}, {} },
                                       Equalizing { std::vector<double>(31, 0.0), { bell(100.0, 0.0, 1.0) }, 0.0 } }) {
        Player player;
        player.sound(with(nothing));
        player.track(makeWav(sound), 1);
        player.send(Kind::Play);
        checkBytes(player.run(kSecond), slice(whole, 4, 0, kSecond), 4, "with a flat equalizer");
        const State state = player.state();
        CHECK(state.pure && !state.equalized && state.highest == 0.0 && state.pregain == 0.0);
        CHECK(state.wishes.equalizer == nothing);
        // On and off again: the sound is the file's own once more.
        player.sound(with(kLowBoost));
        player.run(kSecond / 2);
        CHECK(!player.state().pure && player.state().equalized && std::abs(player.state().pregain + 12.0) < 1e-6);
        player.sound(with(nothing));
        player.run(kSecond / 2);
        checkBytes(player.run(kSecond), slice(whole, 4, 2 * kSecond, kSecond), 4, "switched off again");
        CHECK(player.state().pure && !player.state().equalized);
        player.clean();
    }
    // A gain of one's own before a flat curve is that gain and nothing else.
    const std::vector<float> samples = music(48000, 2.0);
    const Numbers got = played(floatWav(48000, 2, samples), { {}, {}, -6.0 }, kSecond);
    for (size_t i = 0; i < got.size(); ++i)
        CHECK(std::abs(got[i] - double(samples[i]) * std::pow(10.0, -0.3)) < kRounded);
}

TEST(a_boost_of_loud_music_leaves_the_limiter_little_to_do)
{
    // As loud as songs are made today: noise and tones pressed against full scale.
    Random random(12);
    std::vector<float> samples;
    double low_ = 0;
    for (int64_t i = 0; i < 6 * kSecond; ++i) {
        const double t = double(i) / double(kSecond), beat = std::exp(-6.0 * std::fmod(t, 0.5));
        low_ += 0.05 * (2.0 * random.unit() - 1.0 - low_);
        const double sum = 1.2 * beat * std::sin(kTurn * 55.0 * t) + 0.5 * std::sin(kTurn * 220.0 * t) + 0.3 * std::sin(kTurn * 3300.0 * t)
            + 2.0 * low_ + 0.3 * (2.0 * random.unit() - 1.0);
        samples.insert(samples.end(), 2, float(0.999 * std::tanh(1.5 * sum)));
    }
    const Bytes song = floatWav(48000, 2, samples);
    std::string told;
    for (const auto &[name, wish] : std::vector<std::pair<std::string, Equalizing>> {
             { "60 Hz", { {}, { bell(60.0, 12.0, 1.0) }, {} } }, { "a low shelf", { {}, { low(100.0, 12.0, 2.0) }, {} } },
             { "a high shelf", { {}, { high(8000.0, 12.0, 2.0) }, {} } }, { "31 sliders", { someSliders(31, 2), {}, {} } },
             { "60 Hz without the gain before it", { {}, { bell(60.0, 12.0, 1.0) }, 0.0 } } }) {
        const Case at(name);
        Player player(stream(SampleType::F32));
        player.sound(with(wish));
        player.track(song, 1);
        player.send(Kind::Play);
        for (const double value : heard(player, 5 * kSecond))
            CHECK(std::abs(value) <= 1.0);
        const double part = 100.0 * double(player.state().limited) / double(5 * kSecond + kSecond / 2); // so much is mixed
        told += (told.empty() ? "" : ", ") + name + " " + shown(part, 2) + " %";
        CHECK(wish.pregain ? part > 20.0 : part < 1.0);
        player.clean();
    }
    note("of the sound the limiter works on, with a boost of 12 dB: " + told);
}

TEST(what_no_equalizer_can_be_is_refused_in_a_sentence)
{
    const Sound sound = makeLoud(48000, 2, 16, 4 * kSecond);
    Player player;
    player.sound(with(kLowBoost));
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    player.run(kSecond / 4);
    std::vector<double> odd(31, 0.0);
    odd[30] = kNotANumber;
    const std::vector<Band> many(65, bell(1000.0, 1.0, 1.0)), tower(5, bell(1000.0, 20.0, 1.0)), pit(5, bell(1000.0, -20.0, 1.0));
    const std::vector<Equalizing> wrong {
        { { 1.0 }, {}, {} }, { std::vector<double>(9, 1.0), {}, {} }, { std::vector<double>(100000, 1.0), {}, {} }, { odd, {}, {} },
        { std::vector<double>(10, 15.1), {}, {} }, { std::vector<double>(10, -kNoEnd), {}, {} },
        { {}, { bell(kNotANumber, 1.0, 1.0) }, {} }, { {}, { bell(1000.0, kNotANumber, 1.0) }, {} }, { {}, { bell(1000.0, 1.0, kNotANumber) }, {} },
        { {}, { low(0.0, 1.0, 1.0) }, {} }, { {}, { low(-100.0, 1.0, 1.0) }, {} }, { {}, { high(kNoEnd, 1.0, 1.0) }, {} },
        { {}, { bell(1000.0, 25.0, 1.0) }, {} }, { {}, { bell(1000.0, 1.0, 0.0) }, {} }, { {}, { bell(1000.0, 1.0, -1.0) }, {} },
        { {}, { bell(1000.0, 1.0, 1e9) }, {} }, { {}, many, {} }, { {}, tower, {} }, { {}, pit, {} },
        { {}, {}, kNotANumber }, { {}, {}, kNoEnd }, { {}, {}, 1000.0 },
    };
    for (size_t i = 0; i < wrong.size(); ++i) {
        const Case at("wish " + std::to_string(i));
        player.sound(with(wrong[i]));
        player.run(kSecond / 100);
        const State state = player.state();
        CHECK(!state.results.empty() && state.results.back().kind == Result::Kind::Refused);
        const std::string &text = state.results.back().reason.text;
        CHECK(text.size() > 20 && text.back() == '.');
        CHECK(state.wishes.equalizer == kLowBoost && state.equalized); // what was, is
    }
    player.clean();
}

TEST(whatever_is_allowed_gives_a_sound_within_full_scale)
{
    // Records of all kinds at once, up to their limits, at every rate, with noise at full scale: every number is one.
    Random random(77);
    int allowed = 0, refused = 0;
    for (int round = 0; round < std::min(effort() * 10, 400); ++round) {
        const Case at("round " + std::to_string(round));
        const auto between = [&random](double least, double most) { return least + (most - least) * random.unit(); };
        Equalizing wish;
        if (random.below(2))
            wish.sliders = someSliders(std::vector<size_t> { 10, 15, 31 }[size_t(random.below(3))], random.next(), 15.0);
        for (int64_t i = random.below(9); i > 0; --i)
            wish.bands.push_back({ Kind_(random.below(3)), 10.0 * std::pow(2400.0, random.unit()), between(-24.0, 24.0),
                                   0.1 * std::pow(60.0, random.unit()) });
        if (random.below(3) == 0)
            wish.pregain = between(-24.0, 24.0);
        Curve curve;
        if (curve.draw(wish).failed()) {
            ++refused;
            continue;
        }
        ++allowed;
        const uint32_t rate = std::vector<uint32_t> { 8000, 22050, 44100, 48000, 96000, 192000, 384000 }[size_t(random.below(7))];
        const Equalizer equalizer(curve, rate);
        CHECK(equalizer.warmth() > 0 && equalizer.warmth() <= int64_t(rate));
        CHECK(equalizer.length() >= 4 && equalizer.length() <= 128);
        Numbers sound;
        for (int i = 0; i < 20000; ++i)
            sound.push_back(random.below(2) ? 1.0 : -1.0);
        const Numbers got = through(equalizer, sound);
        const double most = 60.0 + 24.0 + 60.0; // every partial wave at its highest at once is not more than this
        for (const double value : got)
            CHECK(std::isfinite(value) && decibels(std::abs(value)) < most);
    }
    CHECK(allowed > 3 * refused);
}

TEST(silence_behind_a_sound_becomes_nothing_and_costs_nothing)
{
    const Equalizer equalizer(drawn({ {}, { bell(4000.0, 12.0, 1.0), bell(9000.0, -12.0, 1.0), high(6000.0, 6.0, 2.0) }, {} }), 48000);
    Numbers sound(size_t(2 * kSecond), 0.0), memory(equalizer.remembers(1), 0.0);
    for (size_t i = 0; i < 100; ++i)
        sound[i] = i % 7 ? 0.5 : -0.9;
    for (int64_t done = 0; done < 2 * kSecond; done += 480) {
        equalizer.pass(memory.data(), sound.data() + done, 480, 1);
        for (const double value : memory)
            CHECK(std::fpclassify(value) != FP_SUBNORMAL); // with these the processor is a hundred times slower
    }
    for (const double value : sound)
        CHECK(std::fpclassify(value) != FP_SUBNORMAL);
    CHECK(std::all_of(memory.begin(), memory.end(), [](double value) { return value == 0.0; }));
    CHECK(std::all_of(sound.begin() + kSecond, sound.end(), [](double value) { return value == 0.0; }));
    volatile double least = std::numeric_limits<double>::min(); // and outside of it numbers are as everywhere
    CHECK(least / 2.0 != 0.0);
}

TEST(a_step_back_gives_the_same_equalized_numbers_again)
{
    const std::vector<float> samples = music(48000, 4.0, 0.6); // the limiter works, too
    const Bytes song = floatWav(48000, 2, samples);
    Bell mixer, control;
    const auto deck = std::make_shared<Deck>(std::make_shared<Song>(1, Player::reading(song)), 0, mixer, control);
    while (!deck->ready())
        std::this_thread::yield();
    const Format format = deck->format();
    const std::vector<Cue> row { Cue { deck, nullptr, SpeakerMap(format, format), 1.0, {} } };
    const auto sliders = std::make_shared<const Equalizer>(drawn(manySliders()), 48000);
    const auto boost = std::make_shared<const Equalizer>(drawn({ {}, { bell(30.0, 12.0, 1.0) }, 0.0 }), 48000);
    constexpr int64_t kAhead = kSecond / 2;
    Finish finish(format, kAhead);
    Random random(3);
    const auto mixOn = [&](int64_t most) {
        Numbers all;
        while (int64_t(all.size() / 2) < most && !finish.over()) {
            const int64_t wanted = std::min<int64_t>(most - int64_t(all.size() / 2), 1 + random.below(4000));
            const size_t had = all.size();
            all.resize(had + size_t(wanted) * 2);
            std::vector<uint8_t> depths(size_t(wanted), 0);
            std::vector<float> seen(size_t(wanted) * 2);
            const Finish::Piece piece = finish.mix(all.data() + had, depths.data(), seen.data(), wanted);
            all.resize(had + size_t(piece.frames) * 2);
            CHECK(piece.name.track == 1 || piece.frames == 0);
            CHECK(std::all_of(depths.begin(), depths.begin() + ptrdiff_t(piece.frames), [](uint8_t is) { return is == kAltered; }));
            if (piece.frames == 0)
                std::this_thread::yield();
        }
        return all;
    };
    finish.begin(row, 0, { sliders, nullptr });
    const Numbers whole = mixOn(3 * kSecond);
    finish.begin(row, 0, { boost, nullptr });
    const Numbers other = mixOn(3 * kSecond);
    for (int i = 0; i < 40; ++i) {
        const int64_t reached = 1 + random.below(2 * kSecond), place = std::max<int64_t>(reached - random.below(kAhead), 0);
        const Case at("round " + std::to_string(i) + ", from " + std::to_string(reached) + " back to " + std::to_string(place));
        finish.begin(row, 0, { i % 2 ? boost : sliders, nullptr });
        mixOn(reached);
        if (i % 2)
            CHECK(finish.change(row, { sliders, nullptr }));
        finish.back(place);
        const int64_t again = std::min<int64_t>(random.below(kAhead / 2), 2 * kSecond);
        mixOn(again); // and once more from there
        finish.back(place + again / 2);
        const Numbers got = mixOn(kSecond / 2), wanted(whole.begin() + (place + again / 2) * 2, whole.end());
        if (i % 2 == 0)
            CHECK(std::equal(got.begin(), got.end(), wanted.begin()));
        else if (place + again / 2 > 2 * kSecond / 3) // the limiter comes back over a second or so: it is near, not the same
            CHECK(apart(got, wanted, 0, int64_t(got.size() / 2)) < 0.02);
    }
    CHECK(apart(whole, other, kSecond, 2 * kSecond) > 0.1);
}

TEST(an_equalizer_takes_two_percent_of_one_core_at_most)
{
    const bool counts = effort() < 100; // a checked build is no measure
    const double seconds = counts ? 1.0 : 0.05;
    constexpr int64_t kPiece = 4096;
    const Curve curve = drawn({ someSliders(31, 9), {}, {} });
    Random random(3);
    std::string told;
    double heaviest = 0;
    for (const auto &[rate, channels] : { std::pair { 44100u, 2u }, std::pair { 192000u, 2u }, std::pair { 192000u, 8u } }) {
        const Equalizer equalizer(curve, rate);
        Numbers memory(equalizer.remembers(channels), 0.0), sound(size_t(kPiece) * channels), piece;
        for (double &value : sound)
            value = 1.6 * random.unit() - 0.8;
        const double part = share(seconds, [&] {
            for (int64_t done = 0; done < int64_t(seconds * rate); done += kPiece) {
                piece = sound;
                equalizer.pass(memory.data(), piece.data(), kPiece, channels);
            }
        });
        CHECK(std::isfinite(memory[0]));
        told += (told.empty() ? "" : ", ") + std::to_string(rate / 1000) + " kHz " + (channels == 2 ? "stereo " : "in eight channels ")
            + shown(part, 2) + " %";
        heaviest = channels == 2 ? std::max(heaviest, part) : heaviest;
    }
    const double making = share(1.0, [&] {
        for (int i = 0; i < (counts ? 20 : 1); ++i)
            CHECK(Equalizer(drawn({ someSliders(31, uint64_t(i)), {}, {} }), 44100).length() > 0);
    });
    note("an equalizer with 31 sliders, of one core: " + told + "; to make one takes " + shown(making / (counts ? 2.0 : 0.1), 2) + " ms");
    CHECK(!counts || heaviest < 2.0);
}
