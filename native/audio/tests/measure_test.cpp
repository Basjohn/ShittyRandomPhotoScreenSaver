// One pass over a song: the signals by which the standards judge a loudness meter, made here from their descriptions, and
// songs in every format, in parts and damaged, measured as they are played.
#include <atomic>
#include <chrono>
#include <thread>

#include "../src/measure.h"
#include "../src/sound/widen.h"
#include "numbers.h"
#include "player.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr uint32_t kRates[] = { 8000, 11025, 22050, 32000, 44100, 48000, 88200, 96000, 192000, 384000 };
const std::atomic<bool> kGoOn { false };

Format formatOf(uint32_t rate, uint32_t channels, uint32_t layout = 0)
{
    return { rate, channels, layout ? layout : usualLayout(channels), SampleType::F64, 64, false };
}

// So long at these levels, one for each channel, in dB of full scale at the top of the wave.
struct Stretch {
    std::vector<double> levels;
    double seconds;
};

Numbers tones(uint32_t rate, double frequency, const std::vector<Stretch> &stretches)
{
    Numbers all;
    int64_t at = 0;
    for (const Stretch &one : stretches)
        for (const int64_t end = at + std::llround(one.seconds * rate); at < end; ++at)
            for (const double level : one.levels)
                all.push_back(std::pow(10.0, level / 20.0) * std::sin(kTurn * frequency * double(at) / rate));
    return all;
}

// Fed in pieces of changing size.
Meter metered(const Format &format, const Numbers &frames, uint64_t seed = 1)
{
    Random random(seed);
    Meter meter;
    const auto all = int64_t(frames.size() / format.channels);
    for (int64_t at = 0; at < all;) {
        const int64_t part = std::min(1 + random.below(Meter::kMostFed), all - at);
        meter.begin(format);
        meter.feed(frames.data() + at * format.channels, part);
        at += part;
    }
    meter.finish();
    return meter;
}

void checkLoudness(std::optional<double> got, double wanted, double most = 0.1)
{
    const Case at("measured " + (got ? shown(*got, 3) : "nothing") + ", wanted " + shown(wanted, 3));
    CHECK(got && std::abs(*got - wanted) <= most);
}

void checkPeak(double got, double wanted) // both in dB. What the standards allow
{
    const Case at("measured " + shown(got, 3) + " dB, wanted " + shown(wanted, 3));
    CHECK(got <= wanted + 0.2 && got >= wanted - 0.4);
}

Measurement measured(const Bytes &file, size_t places = 100)
{
    MemoryReader reader(file);
    const auto found = measure(reader, places, kGoOn);
    CHECK(found.has_value());
    return *found;
}

void checkAlike(const Measurement &got, const Measurement &wanted)
{
    CHECK_SAME(got.loudness.value_or(0.0), wanted.loudness.value_or(0.0));
    CHECK(got.counts == wanted.counts);
    CHECK_SAME(got.peak, wanted.peak);
    CHECK_SAME(got.mixture, wanted.mixture);
    CHECK_SAME(got.frames, wanted.frames);
    CHECK(got.waveform == wanted.waveform && got.line == wanted.line);
}

Bytes wavOf(uint32_t rate, uint32_t channels, const Numbers &sound)
{
    std::vector<float> narrow;
    for (const double value : sound)
        narrow.push_back(float(value));
    return floatWav(rate, channels, narrow);
}

Sound cut(const Sound &sound, int64_t first, int64_t last)
{
    return { sound.rate, sound.channels, sound.bits,
             { sound.samples.begin() + ptrdiff_t(first * sound.channels), sound.samples.begin() + ptrdiff_t(last * sound.channels) } };
}

// A disk that counts, and that somebody stops waiting for once it has given so much.
class Counted final : public Reader {
public:
    Counted(Bytes data, std::atomic<bool> &stop, uint64_t most) : inner_(std::move(data)), stop_(stop), most_(most) { }
    uint64_t size() const override { return inner_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        given += n;
        if (given > most_)
            stop_.store(true);
        return inner_.read(at, to, n);
    }
    uint64_t given = 0;

private:
    MemoryReader inner_;
    std::atomic<bool> &stop_;
    uint64_t most_;
};

} // namespace

TEST(the_signals_of_ebu_tech_3341_have_the_loudness_it_says)
{
    const auto both = [](double level) { return std::vector { level, level }; };
    const std::vector<std::pair<std::vector<Stretch>, double>> signals {
        { { { both(-23), 20 } }, -23 },
        { { { both(-33), 20 } }, -33 },
        { { { both(-36), 10 }, { both(-23), 60 }, { both(-36), 10 } }, -23 },
        { { { both(-72), 10 }, { both(-36), 10 }, { both(-23), 60 }, { both(-36), 10 }, { both(-72), 10 } }, -23 },
        { { { both(-26), 20 }, { both(-20), 20.1 }, { both(-26), 20 } }, -23 },
        { { { { -28, -28, -24, -30, -30 }, 20 } }, -23 }, // front, middle and back
        // Of EBU Tech 3342, which is about the range of loudness: what the quiet half has to say to the whole is known too.
        { { { both(-20), 20 }, { both(-30), 20 } }, -22.6 },
        { { { both(-20), 20 }, { both(-15), 20 } }, -16.8 },
        { { { both(-40), 20 }, { both(-20), 20 } }, -20 },
        { { { both(-50), 20 }, { both(-35), 20 }, { both(-20), 20 }, { both(-35), 20 }, { both(-50), 20 } }, -24.5 },
    };
    for (const uint32_t rate : { 32000u, 44100u, 48000u, 88200u, 96000u, 192000u })
        for (size_t i = 0; i < signals.size(); ++i) {
            const auto &[stretches, wanted] = signals[i];
            const Case at("signal " + std::to_string(i + 1) + " at " + std::to_string(rate) + " Hz");
            checkLoudness(metered(formatOf(rate, uint32_t(stretches[0].levels.size())), tones(rate, 1000, stretches)).loudness(), wanted);
        }
}

TEST(every_tone_and_every_speaker_counts_as_itu_r_bs_1770_says)
{
    // What the standard's two filters do to a tone, from its table for 48 kHz. ITU-R BS.2217 has such tones as files.
    const auto heard = [](double frequency) {
        const std::complex<double> z = std::polar(1.0, -kTurn * frequency / 48000.0);
        const auto strength = [&z](double b0, double b1, double b2, double a1, double a2) {
            return std::norm((b0 + z * (b1 + z * b2)) / (1.0 + z * (a1 + z * a2)));
        };
        return strength(1.53512485958697, -2.69169618940638, 1.19839281085285, -1.69065929318241, 0.73248077421585)
             * strength(1.0, -2.0, 1.0, -1.99004745483398, 0.99007225036621);
    };
    for (const uint32_t rate : kRates)
        for (const double frequency : { 25.0, 40.0, 100.0, 500.0, 1000.0, 2000.0, 4000.0, 10000.0 }) {
            if (frequency > rate * 0.42)
                continue;
            const Case at(std::to_string(rate) + " Hz, a tone of " + shown(frequency, 0));
            const Numbers sound = tones(rate, frequency, { { { -24, -24 }, 8 } });
            // Where the ear's curve rises, a rate that ends soon behind it cannot follow it any nearer.
            checkLoudness(metered(formatOf(rate, 2), sound).loudness(), -24 - 0.691 + 10 * std::log10(heard(frequency)), rate < 16000 ? 0.25 : 0.1);
        }

    // One channel after the other. Those beside the listener count 1.41 times, the bass not at all.
    const uint32_t sevenAndOne = 0x63F, sixAndOne = 0x70F;
    for (const auto &[layout, weights] : { std::pair { 0x3Fu, std::vector<double> { 1, 1, 1, 0, 1.41, 1.41 } },
                                           std::pair { 0x60Fu, std::vector<double> { 1, 1, 1, 0, 1.41, 1.41 } },
                                           std::pair { sevenAndOne, std::vector<double> { 1, 1, 1, 0, 1, 1, 1.41, 1.41 } },
                                           std::pair { sixAndOne, std::vector<double> { 1, 1, 1, 0, 1, 1.41, 1.41 } },
                                           std::pair { 0x33u, std::vector<double> { 1, 1, 1.41, 1.41 } },
                                           std::pair { 0x4u, std::vector<double> { 2 } } }) // both sides play it
        for (size_t c = 0; c < weights.size(); ++c) {
            const Case at("speakers " + std::to_string(layout) + ", channel " + std::to_string(c));
            std::vector<double> levels(weights.size(), -400.0);
            levels[c] = -20;
            const auto loudness = metered(formatOf(48000, uint32_t(weights.size()), layout), tones(48000, 1000, { { levels, 3 } })).loudness();
            if (weights[c] == 0.0)
                CHECK(!loudness);
            else
                checkLoudness(loudness, -20 - 3.01 + 10 * std::log10(weights[c]), 0.02);
        }
}

TEST(what_is_quiet_or_short_does_not_count)
{
    const Format format = formatOf(48000, 2);
    CHECK(!metered(format, Numbers(size_t(48000 * 2 * 3), 0.0)).loudness()); // silence
    CHECK(!metered(format, tones(48000, 1000, { { { -75, -75 }, 3 } })).loudness());
    CHECK(!metered(format, tones(48000, 1000, { { { -20, -20 }, 0.39 } })).loudness()); // no piece is whole
    CHECK(metered(format, tones(48000, 1000, { { { -20, -20 }, 0.41 } })).loudness().has_value());
    CHECK(!Meter().loudness());
    CHECK(!loudnessOf({}));
    // A minute of silence, or of what is 10 LU below the mean, changes a song's loudness no more than the edges of it do.
    checkLoudness(metered(format, tones(48000, 1000, { { { -20, -20 }, 20 }, { { -90, -90 }, 60 } })).loudness(), -20, 0.05);
    checkLoudness(metered(format, tones(48000, 1000, { { { -20, -20 }, 20 }, { { -34, -34 }, 20 } })).loudness(), -20, 0.05);
}

TEST(the_highest_value_is_found_between_the_samples)
{
    // The tones of EBU Tech 3341: a part of the rate, how high, and where in the wave the first sample lies.
    struct Tone {
        double part, height, turned;
    };
    double least = 1e9, most = -1e9;
    for (const uint32_t rate : kRates)
        for (const auto &[part, height, turned] : { Tone { 4, 0.5, 0 }, Tone { 4, 0.5, 45 }, Tone { 6, 0.5, 60 }, Tone { 8, 0.5, 67.5 }, Tone { 4, 1.41, 45 } }) {
            const Case at(std::to_string(rate) + " Hz, a tone of a " + shown(part, 0) + ". of it, turned by " + shown(turned));
            if (rate >= 176400) // here nobody may hear the tones, and what can be heard is found in the samples themselves
                continue;
            Numbers sound;
            const int64_t frames = rate / 2, edge = rate / 20;
            for (int64_t i = 0; i < frames; ++i) // it swells and fades, or its edges would be higher than itself
                sound.push_back(height * std::min({ double(i) / double(edge), double(frames - i) / double(edge), 1.0 })
                                * std::sin(kTurn * (double(i) / part + turned / 360.0)));
            const double got = decibels(metered(formatOf(rate, 1), sound).peak());
            checkPeak(got, decibels(height));
            least = std::min(least, got - decibels(height)), most = std::max(most, got - decibels(height));
        }
    note("tones between the samples: " + shown(least, 2) + " to " + shown(most, 2) + " dB");

    // Sounds of many tones up to 0.4 of the rate, or to 20 kHz. What lies between their samples is computed from the tones.
    Random random(3);
    least = 1e9, most = -1e9;
    for (int i = 0; i < 200; ++i) {
        const uint32_t rate = kRates[random.below(std::size(kRates))];
        std::vector<std::array<double, 3>> all;
        double height = 0.0;
        for (int k = 0; k < 12; ++k)
            all.push_back({ random.unit() * std::min(0.38, 20000.0 / rate), random.unit(), random.unit() * kTurn });
        const auto valueAt = [&all](double frame) {
            double sum = 0.0;
            for (const auto &[turns, level, turned] : all)
                sum += level * std::sin(kTurn * turns * frame + turned);
            return sum * std::exp(-std::pow((frame - 600.0) / 200.0, 2.0));
        };
        for (double frame = 0; frame < 1200; frame += 1.0 / 32.0)
            height = std::max(height, std::abs(valueAt(frame)));
        Numbers sound(1200);
        for (size_t k = 0; k < sound.size(); ++k)
            sound[k] = valueAt(double(k));
        const Case at("sound " + std::to_string(i) + " at " + std::to_string(rate) + " Hz");
        const double got = decibels(metered(formatOf(rate, 1), sound, uint64_t(i)).peak());
        checkPeak(got, decibels(height));
        least = std::min(least, got - decibels(height)), most = std::max(most, got - decibels(height));
    }
    note("sounds between the samples: " + shown(least, 2) + " to " + shown(most, 2) + " dB");
    // The very last sample counts, and the very first.
    for (const bool last : { false, true }) {
        Numbers sound(3000);
        (last ? sound.back() : sound.front()) = -0.75;
        CHECK(std::abs(metered(formatOf(44100, 1), sound).peak() - 0.75) < 0.05);
    }
}

TEST(the_mixture_of_many_channels_is_as_high_as_it_gets_on_two_speakers)
{
    constexpr double kHalf = 0.7071067811865476;
    const auto wave = [](const std::vector<double> &heights) {
        Numbers all;
        for (int64_t i = 0; i < 24000; ++i)
            for (const double height : heights)
                all.push_back(height * std::sin(kTurn * double(i) / 48.0));
        return all;
    };
    const auto check = [&wave](const std::vector<double> &heights, double peak, double mixture, uint32_t layout = 0) {
        const Meter meter = metered(formatOf(48000, uint32_t(heights.size()), layout), wave(heights));
        const Case at("peak " + shown(meter.peak(), 4) + ", mixture " + shown(meter.mixture(), 4) + ", wanted " + shown(mixture, 4));
        CHECK(std::abs(meter.peak() - peak) < 0.002 && std::abs(meter.mixture() - mixture) < 0.002);
    };
    check({ 0.5 }, 0.5, 0.5);
    check({ 0.25, 0.5 }, 0.5, 0.5);
    check({ 0.5, 0.25, 0.4, 0.9, 0.3, 0.1 }, 0.9, 0.5 + kHalf * 0.4 + kHalf * 0.3); // the bass is left out
    check({ 0.5, 0.25, -0.4, 0.0, 0.3, 0.1 }, 0.5, 0.5 - kHalf * 0.4 + kHalf * 0.3); // they weaken each other
    check({ 0.9, 0.9, 0.9, 0.0, 0.9, 0.9 }, 0.9, 0.9 * (1 + 2 * kHalf));
    // A song that goes on in stereo: the higher of the two.
    Meter meter;
    const Numbers first = wave({ 0.2, 0.2, 0.4, 0, 0, 0 }), second = wave({ 0.6, 0.1 });
    for (const auto &[frames, channels] : { std::pair { &first, 6u }, std::pair { &second, 2u } }) {
        meter.begin(formatOf(48000, channels));
        meter.feed(frames->data(), 85 * 48); // whole waves
    }
    meter.finish();
    CHECK(std::abs(meter.mixture() - 0.6) < 0.01);
}

TEST(a_song_measures_the_same_however_its_packets_are_cut)
{
    for (const uint32_t rate : { 8000u, 11025u, 44100u, 96000u })
        for (const uint32_t channels : { 1u, 2u, 3u, 6u, 8u }) {
            const Case at(std::to_string(rate) + " Hz in " + std::to_string(channels) + " channels");
            const Sound sound = makeSound(rate, channels, 16, rate * 2 + 77);
            Numbers frames;
            for (const int32_t sample : sound.samples)
                frames.push_back(double(sample) / 32768.0);
            const Meter one = metered(formatOf(rate, channels), frames, 1), two = metered(formatOf(rate, channels), frames, 99);
            CHECK(one.loudness().has_value() && one.loudness() == two.loudness());
            CHECK(one.counts() == two.counts() && one.peak() == two.peak() && one.mixture() == two.mixture() && one.line() == two.line());

            const Measurement whole = measured(makeWav(sound));
            CHECK(whole.loudness == one.loudness() && whole.counts == one.counts() && whole.peak == one.peak() && whole.mixture == one.mixture());
            // And as a song in parts, which are unpacked one after the other.
            for (const int64_t place : { int64_t(1), int64_t(rate) / 7, sound.frames() - 5000 })
                if (rate != 11025) { // which the stream's description could not name
                    std::vector<Mark> marks;
                    const Measurement parts = measured(joined(makeFlac(cut(sound, 0, place), marks), makeFlac(cut(sound, place, sound.frames()), marks)));
                    CHECK(!parts.trouble.failed());
                    checkAlike(parts, whole);
                }
        }
}

TEST(every_format_is_measured_as_it_is_played_and_known_again_with_other_tags)
{
    const Sound sound = makeSound(48000, 2, 16, 60000);
    const Notes notes { "REPLAYGAIN_TRACK_GAIN=-7.25 dB", "TITLE=" + std::string(3000, 'x') };
    std::vector<Digest::Value> all;
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        const Bytes file = kind.make(sound, {});
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        const Bytes heard = readOn(*track);
        Numbers frames(heard.size() / sampleBytes(track->format().type));
        widen(track->format().type, heard.data(), frames.data(), frames.size());
        const Meter meter = metered(track->format(), frames);

        const Measurement found = measured(file), again = measured(kind.make(sound, notes));
        CHECK(!found.trouble.failed() && found.gaps.empty());
        CHECK(found.format == track->format() && found.codec == track->codec());
        CHECK_SAME(found.frames, int64_t(frames.size() / 2));
        CHECK(found.loudness.has_value() && found.loudness == meter.loudness() && found.counts == meter.counts());
        CHECK(found.peak == meter.peak() && found.mixture == meter.mixture());
        checkAlike(again, found);
        CHECK(again.packets == found.packets);
        if (std::string(kind.name) == "WAV") { // whose packets are the sound as it lies there
            Digest wanted;
            wanted.add(heard.data(), heard.size());
            CHECK(found.packets == wanted.finish());
        }
        CHECK(measured(kind.make(makeSound(48000, 2, 16, 60001, 2), {})).packets != found.packets);
        all.push_back(found.packets);
    }
    note(std::to_string(all.size()) + " formats measured");
}

TEST(a_digest_is_blake2b_however_the_bytes_come)
{
    const auto digest = [](const Bytes &bytes, uint64_t seed) {
        Random random(seed);
        Digest all;
        for (size_t at = 0; at < bytes.size();) {
            const size_t part = std::min(size_t(random.below(300)), bytes.size() - at);
            all.add(bytes.data() + at, part);
            at += part;
        }
        std::string text;
        for (const uint8_t byte : all.finish())
            text += "0123456789abcdef"[byte >> 4], text += "0123456789abcdef"[byte & 15];
        return text;
    };
    // hashlib.blake2b(bytes(i % 251 for i in range(n)), digest_size=16).hexdigest()
    for (const auto &[count, wanted] : { std::pair { 0, "cae66941d9efbd404e4d88758ea67670" }, std::pair { 1, "7025e075d5e2f6cde3cc051a31f07660" }, std::pair { 128, "a74787004ef589e31149183900d0294a" },
                                         std::pair { 129, "aaf1b0371f6d4ee49ee4fb5ddd9c49ef" }, std::pair { 100000, "7bafffc74b44b4a80f347888022ba2ae" } })
        for (uint64_t seed = 0; seed < 5; ++seed) {
            Bytes bytes;
            for (int i = 0; i < count; ++i)
                bytes.push_back(uint8_t(i % 251));
            CHECK_SAME(digest(bytes, seed), std::string(wanted));
        }
}

TEST(an_album_is_as_loud_as_its_songs_in_a_row)
{
    const Format format = formatOf(44100, 2);
    Random random(8);
    double worst = 0.0;
    for (int round = 0; round < 6; ++round) {
        LoudnessCounts all {};
        Numbers row;
        for (int song = 0; song < 4; ++song) {
            std::vector<Stretch> stretches;
            for (int i = 0; i < 5; ++i) {
                const double level = -10 - 30 * random.unit();
                stretches.push_back({ { level, level - 2 }, 3 + 4 * random.unit() });
            }
            const Numbers one = tones(44100, 300 + 100 * song, stretches);
            const Meter meter = metered(format, one);
            const LoudnessCounts counts = meter.counts();
            worst = std::max(worst, std::abs(*loudnessOf(counts) - *meter.loudness()));
            for (size_t i = 0; i < counts.size(); ++i)
                all[i] += counts[i];
            row.insert(row.end(), one.begin(), one.end());
        }
        const Case at("album " + std::to_string(round));
        checkLoudness(loudnessOf(all), *metered(format, row).loudness());
    }
    CHECK(worst <= 0.05);
}

TEST(the_waveform_has_the_lowest_and_the_highest_value_of_every_place)
{
    // One channel rises from nothing to 0.5, the other falls to -0.25.
    constexpr int kPlaces = 50;
    const auto check = [](const Measurement &found, double seconds, double heard = 1.0) {
        CHECK_SAME(found.waveform.size(), size_t(kPlaces) * 2);
        CHECK(std::abs(double(found.frames) / found.format.rate - seconds) < 0.001);
        for (int place = 0; place < kPlaces; ++place) {
            const Case at("place " + std::to_string(place));
            const double ends = double(place + 1) / kPlaces, loose = 1.0 + 127.0 / kPlaces / 8.0 + 127.0 / double(found.frames);
            if (double(place - 1) / kPlaces >= heard) {
                CHECK(found.waveform[size_t(place) * 2] == 0 && found.waveform[size_t(place) * 2 + 1] == 0);
            } else if (ends < heard) {
                CHECK(std::abs(found.waveform[size_t(place) * 2 + 1] / 127.0 * found.peak - 0.5 * ends) <= loose / 127.0);
                CHECK(std::abs(found.waveform[size_t(place) * 2] / 127.0 * found.peak + 0.25 * ends) <= loose / 127.0);
            }
        }
    };
    const auto ramp = [](uint32_t rate, double from, double to, double seconds) { // the frames of a ramp over so many seconds
        Numbers all;
        for (int64_t i = std::llround(from * rate); i < std::llround(to * rate); ++i)
            for (const double end : { 0.5, -0.25 })
                all.push_back(end * double(i) / (seconds * rate));
        return all;
    };
    for (const double seconds : { 0.004, 0.3, 1.0, 7.7, 40.0 })
        for (const uint32_t rate : { 8000u, 44100u, 96000u }) {
            const Case at(shown(seconds, 3) + " s at " + std::to_string(rate) + " Hz");
            check(measured(wavOf(rate, 2, ramp(rate, 0, seconds, seconds)), kPlaces), seconds);
        }
    // One frame in every place is all there is in it.
    constexpr size_t kEach = 6400;
    Numbers clicks(kEach * kPlaces * 2, 0.0);
    for (size_t place = 0; place < kPlaces; ++place) {
        const size_t frame = place * kEach + kEach / 4 + place * 1237 % (kEach / 2);
        clicks[frame * 2] = 0.5, clicks[frame * 2 + 1] = -0.25;
    }
    const Measurement clicked = measured(wavOf(8000, 2, clicks), kPlaces);
    for (size_t place = 0; place < kPlaces; ++place) {
        const Case at("click " + std::to_string(place));
        CHECK(std::abs(clicked.waveform[place * 2 + 1] / 127.0 * clicked.peak - 0.5) < 0.005);
        CHECK(std::abs(clicked.waveform[place * 2] / 127.0 * clicked.peak + 0.25) < 0.005);
    }
    // A song that changes its rate on the way has every part in its place.
    const auto whole = [&ramp](uint32_t rate, double from, double to) {
        Sound sound { rate, 2, 24, {} };
        for (const double value : ramp(rate, from, to, 9))
            sound.samples.push_back(int32_t(std::lround(value * 8388607.0)));
        return sound;
    };
    std::vector<Mark> marks;
    Bytes file;
    for (const Sound &part : { whole(44100, 0, 0.1), whole(96000, 0.1, 5), whole(48000, 5, 9) })
        file = joined(file, makeFlac(part, marks));
    check(measured(file, kPlaces), 9);
    // Of a FLAC that breaks off, the rest is silent: the seek bar is as long as its description says.
    Bytes broken = makeFlac(whole(48000, 0, 9), marks);
    broken.resize(broken.size() / 2);
    Reason reason;
    const auto track = openTrack(broken, reason);
    CHECK(track != nullptr);
    const double heard = double(readOn(*track).size() / track->format().frameBytes()) / (9 * 48000);
    CHECK(heard > 0.2 && heard < 0.8);
    const Measurement cut = measured(broken, kPlaces);
    CHECK(cut.trouble.failed());
    check(cut, 9, heard);
    // A WAV is as long as the sound in it, whatever it claims, and so is its waveform.
    broken = wavOf(48000, 2, ramp(48000, 0, 10, 5));
    broken.resize(broken.size() / 2);
    const Measurement found = measured(broken, kPlaces);
    CHECK(found.trouble.fault == Fault::CutShort);
    check(found, 5);
}

TEST(the_line_says_of_every_half_second_how_loud_it_is_and_how_high_it_goes)
{
    const std::vector<double> levels { -20, -40, -3, -200, -12.5, -31, -60, -9 };
    for (const uint32_t rate : { 8000u, 44100u, 192000u }) {
        const Case at(std::to_string(rate) + " Hz");
        std::vector<Stretch> song;
        for (const double level : levels)
            song.push_back({ { level, level }, 2.0 });
        song.push_back({ { -20, -20 }, 0.05 }); // half a second that is not whole, and no tenth either
        const Measurement is = measured(wavOf(rate, 2, tones(rate, 997.0, song)));
        CHECK_SAME(is.line.size(), 2 * (4 * levels.size() + 1));
        for (size_t half = 0; half < is.line.size() / 2; ++half) {
            const Case at_("half second " + std::to_string(half));
            const double level = half / 4 < levels.size() ? levels[half / 4] : -20.0;
            const double loud = Meter::ofLine(is.line[2 * half]), high = Meter::ofLine(is.line[2 * half + 1]);
            if (level < -100.0) {
                CHECK(half % 4 == 0 || (is.line[2 * half] == 0 && is.line[2 * half + 1] == 0));
                continue;
            }
            // By BS.1770 a tone of 997 Hz on both front speakers has the loudness that the top of its wave has in dB. Where a
            // louder one ends the ear's filter rings on.
            if (half % 4 > 0)
                CHECK(std::abs(loud - level) < 0.4 && high > level - 0.05 && high < level + 0.4);
        }
    }
    // Louder than the scale goes, and higher: it ends there.
    const Measurement loud = measured(wavOf(48000, 2, tones(48000, 997.0, { { { 12.0, 12.0 }, 1.0 } })));
    CHECK(loud.line == std::vector<uint8_t>(4, 255));
    // A part with another rate goes on where the last one ends, and one highest value counts where it is.
    Numbers first = tones(48000, 997.0, { { { -30, -30 }, 3.25 } }), second = tones(44100, 997.0, { { { -30, -30 }, 3.0 } });
    second[44100 * 2] = 0.9; // at 4.25 s
    Meter meter;
    for (const auto &[rate, part] : { std::pair { 48000u, first }, std::pair { 44100u, second } })
        for (size_t from = 0; from < part.size(); from += 2000) {
            meter.begin(formatOf(rate, 2));
            meter.feed(part.data() + from, int64_t(std::min(part.size() - from, size_t(2000)) / 2));
        }
    meter.finish();
    const std::vector<uint8_t> line = meter.line();
    CHECK_SAME(line.size(), size_t(26));
    for (size_t half = 0; half < 13; ++half) {
        const Case at("half second " + std::to_string(half));
        CHECK(std::abs(Meter::ofLine(line[2 * half + 1]) - (half == 8 ? -0.9 : -30.0)) < (half == 6 ? 3.0 : 0.6));
        CHECK(half == 8 || std::abs(Meter::ofLine(line[2 * half]) + 30.0) < 0.5);
    }
}

TEST(a_damaged_song_is_measured_as_it_is_heard)
{
    std::vector<Mark> marks;
    const Sound sound = makeLoud(44100, 2, 16, 44100 * 3);
    const Bytes good = makeFlac(sound, marks);
    const Bytes file = destroyed(good, marks[5].at, marks[8].at + 20);
    Reason reason;
    const auto track = openTrack(file, reason);
    const Bytes heard = readOn(*track);
    CHECK(!track->gaps().empty());
    Numbers frames(heard.size() / 2);
    widen(SampleType::S16, heard.data(), frames.data(), frames.size());
    const Meter meter = metered(track->format(), frames);
    const Measurement found = measured(file);
    CHECK(found.gaps == track->gaps());
    CHECK(found.loudness == meter.loudness() && found.counts == meter.counts() && found.peak == meter.peak());
    CHECK(found.frames == sound.frames() && found.packets != measured(good).packets);

    // One that cannot be opened says why, and nothing else.
    const Measurement none = measured(Bytes(5000, 7));
    CHECK(none.trouble.fault == Fault::NotThisFormat && none.format.rate == 0 && !none.loudness && none.frames == 0);
    CHECK(none.waveform == std::vector<int8_t>(200));
    // A part that cannot be played ends the song.
    Bytes half = joined(good, good);
    half = destroyed(half, good.size() + 8, half.size());
    const Measurement first = measured(half);
    CHECK(first.trouble.failed());
    CHECK(first.loudness.has_value());
}

TEST(a_measurement_can_be_stopped_between_two_packets)
{
    std::vector<Mark> marks;
    const Bytes file = makeFlac(makeLoud(44100, 2, 16, 44100 * 20), marks);
    std::atomic<bool> stop { false };
    Counted whole(file, stop, UINT64_MAX);
    CHECK(measure(whole, 100, stop).has_value());
    uint64_t opened = 0;
    for (const uint64_t most : { uint64_t(0), whole.given / 3, whole.given / 2 }) {
        stop.store(false);
        Counted reader(file, stop, most);
        CHECK(!measure(reader, 100, stop).has_value());
        opened = std::max(opened, most ? 0 : reader.given); // it had only been opened
        CHECK(opened < whole.given / 4 && reader.given <= std::max(most, opened) + 100000);
    }
}

TEST(a_measurement_can_be_stopped_inside_a_long_packet)
{
    // Six seconds of eight channels in four packets of Monkey's Audio. Once one of them is in memory nothing is read for a
    // good while that could be refused. The stop comes in the middle of the second one, and what counts is the time from
    // there on: the rest of that packet alone would take about a fifth of the whole.
    const auto kind = std::find_if(fileKinds().begin(), fileKinds().end(), [](const FileKind &one) { return one.name == "Monkey's Audio"; });
    CHECK(kind != fileKinds().end());
    const Bytes file = kind->make(makeLoud(48000, 8, 16, 4 * 73728), {});
    using Clock = std::chrono::steady_clock;
    const auto seconds = [](Clock::time_point from, Clock::time_point to) { return std::chrono::duration<double>(to - from).count(); };
    const Clock::time_point begins = Clock::now();
    measured(file);
    const double whole = seconds(begins, Clock::now());
    double after = whole;
    for (int i = 0; i < 3; ++i) { // the best of three: the computer has other things to do as well
        std::atomic<bool> there { false }, stop { false };
        Clock::time_point asked;
        Counted reader(file, there, file.size() / 2);
        std::thread somebody([&there, &stop, &asked, whole] {
            while (!there.load())
                std::this_thread::yield();
            std::this_thread::sleep_for(std::chrono::duration<double>(whole / 20));
            asked = Clock::now();
            stop.store(true);
        });
        const bool found = measure(reader, 100, stop).has_value();
        const Clock::time_point ended = Clock::now();
        somebody.join();
        CHECK(!found);
        after = std::min(after, seconds(asked, ended));
    }
    const Case at(shown(after * 1000, 2) + " ms after the stop, of " + shown(whole * 1000));
    CHECK(after < whole / 20);
}

TEST(a_song_plays_on_while_others_are_measured)
{
    const Bytes measured = makeWav(makeLoud(96000, 2, 24, 96000 * 20)), played = makeWav(makeLoud(48000, 2, 16, 48000 * 4));
    std::atomic<bool> over { false };
    int times = 0;
    std::thread helper([&] {
        while (!over) {
            MemoryReader reader(measured);
            times += measure(reader, 1000, over).has_value();
        }
    });
    Player player({ 48000, 2, FrontLeft | FrontRight, SampleType::F32, 32, false });
    player.track(played, 1);
    player.send(Kind::Play);
    player.settle();
    // By the computer's clock, and without waiting for anybody, as a device asks.
    const auto began = std::chrono::steady_clock::now();
    for (int i = 1; i <= 200; ++i) {
        std::this_thread::sleep_until(began + std::chrono::milliseconds(10) * i);
        player.output.advance(480);
    }
    over = true;
    helper.join();
    const State state = player.state();
    note("measured " + std::to_string(times) + " songs of 20 s in 2 s");
    CHECK(state.late == 0 && state.stalls == 0 && state.breaches == 0);
    CHECK_SAME(state.where(player.output.now()).track, uint64_t(1));
}

TEST(a_measurement_costs_little_more_than_unpacking)
{
    // Songs with nothing to unpack.
    for (const auto &[rate, channels] : { std::pair { 44100u, 2u }, std::pair { 96000u, 2u }, std::pair { 48000u, 6u } }) {
        const Bytes file = makeWav(makeLoud(rate, channels, 16, int64_t(rate) * 20));
        const double cost = share(20, [&file] { measured(file); });
        note(std::to_string(rate) + " Hz in " + std::to_string(channels) + " channels: " + shown(cost * 2.4, 2) + " s for four minutes");
        CHECK(cost < 10.0);
    }
}
