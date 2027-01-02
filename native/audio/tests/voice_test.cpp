// Voice Boost: the leading voice's line is found when a song is measured, and along it the voice's overtones are raised while
// the song plays, for the ear and not for the Visualizers. The same place always gets the same numbers.
#include <algorithm>
#include <cstring>
#include <functional>

#include "../src/engine/finish.h"
#include "../src/measure.h"
#include "../src/sound/alike.h"
#include "../src/sound/lift.h"
#include "../src/sound/voice.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

Format of(uint32_t rate, uint32_t channels) { return { rate, channels, usualLayout(channels), SampleType::F32, 32, false }; }

constexpr double kNotes[] = { 220.0, 262.0, 294.0, 247.0, 330.0, 196.0, 392.0, 294.0 };
constexpr double kNote = 0.6; // seconds of each, and in the last tenth of them nobody sings

// How high the made voice sings at a time, 0: it breathes.
double sungAt(double t)
{
    const double in = std::fmod(t, kNote);
    return in > kNote - 0.1 ? 0.0 : kNotes[size_t(t / kNote) % std::size(kNotes)] * std::exp2(0.02 * std::sin(kTurn * 5.5 * in));
}

struct Song {
    bool voice = true, music = true;
    double wide = 0.0; // 1: the voice's two sides share nothing
};

// A voice with ten overtones in the middle, and round it noise and four notes that each stand to one side.
Numbers made(uint32_t rate, uint32_t channels, double seconds, const Song &song = {}, double from = 0.0)
{
    Random random(3);
    Numbers all;
    double phase = 0.0;
    for (int64_t i = 0; i < int64_t((from + seconds) * rate); ++i) {
        const double t = double(i) / rate, high = sungAt(t), in = std::fmod(t, kNote);
        phase += (high > 0.0 ? high : 200.0) / rate;
        const double loud = high > 0.0 ? std::min({ 1.0, in / 0.03, (kNote - 0.1 - in) / 0.03 }) : 0.0;
        double sung = 0.0, other = 0.0;
        for (int h = 1; h <= 10; ++h) {
            sung += std::sin(kTurn * phase * h + h * h) / h;
            other += std::sin(kTurn * phase * h + h * h + song.wide * kTurn * 0.25 * (h % 2 ? 1 : 3)) / h;
        }
        const double noise = random.unit() - 0.5, more = random.unit() - 0.5;
        const double sides[2] = { 0.05 * std::sin(kTurn * 415.3 * t) + 0.05 * std::sin(kTurn * 1109.0 * t) + 0.02 * noise,
                                  0.05 * std::sin(kTurn * 622.3 * t) + 0.02 * more + 0.03 * std::sin(kTurn * 60.0 * t) };
        if (t < from)
            continue;
        for (uint32_t c = 0; c < channels; ++c)
            all.push_back((song.voice ? 0.06 * loud * (c % 2 ? other : sung) : 0.0)
                          + (!song.music ? 0.0 : channels == 1 ? (sides[0] + sides[1]) / 2.0 : sides[c % 2]));
    }
    return all;
}

Bytes wav(uint32_t rate, uint32_t channels, const Numbers &sound)
{
    std::vector<float> all;
    for (const double value : sound)
        all.push_back(float(value));
    return floatWav(rate, channels, all);
}

std::vector<uint8_t> lineOf(uint32_t rate, uint32_t channels, const Numbers &sound, uint64_t seed = 1, double begins = 0.0)
{
    Random random(seed);
    VoiceFinder finder(kNoStop);
    finder.begin(of(rate, channels), begins);
    const auto all = int64_t(sound.size() / channels);
    for (int64_t at = 0; at < all;) {
        const int64_t part = std::min<int64_t>(1 + random.below(5000), all - at);
        finder.feed(sound.data() + at * channels, part);
        at += part;
    }
    finder.finish({}, {});
    return finder.line();
}

using Voice = std::shared_ptr<const VoiceLine>;

// One that sings the same note all the time, as sure as can be.
Voice steady(double height, double seconds, double sure = 1.0)
{
    std::vector<uint8_t> line;
    for (int i = 0; i < int(seconds * VoiceLine::kPerSecond); ++i) {
        line.push_back(uint8_t(std::lround(1.0 + 72.0 * std::log2(height / VoiceLine::kLowest))));
        line.push_back(uint8_t(std::lround(255.0 * sure)));
    }
    return std::make_shared<const VoiceLine>(std::move(line));
}

// How many places of the made voice have its height, to a half tone, of a hundred.
double right(const VoiceLine &line, double seconds, double later = 0.0)
{
    int all = 0, good = 0;
    for (double t = 0.1; t < seconds - 0.1; t += 0.02) {
        const double in = std::fmod(t, kNote);
        if (in < 0.06 || in > kNote - 0.16)
            continue;
        ++all;
        const VoiceLine::Tone tone = line.at(t + later);
        good += tone.sure > 0.5 && std::abs(12.0 * std::log2(tone.height / sungAt(t))) < 0.5 ? 1 : 0;
    }
    return 100.0 * good / all;
}

// Songs behind one another, without the mixer's fades.
struct Row {
    Bell mixer, control;
    std::vector<Cue> cues;

    explicit Row(const std::vector<Bytes> &songs)
    {
        for (const Bytes &song : songs) {
            const auto deck = std::make_shared<Deck>(std::make_shared<srpss_audio::Song>(cues.size() + 1, Player::reading(song)), 0, mixer, control);
            while (!deck->ready())
                std::this_thread::yield();
            cues.push_back({ deck, nullptr, SpeakerMap(deck->format(), deck->format()), 1.0, {} });
        }
    }
    std::vector<Cue> with(const Voice &voice) const
    {
        std::vector<Cue> all = cues;
        for (Cue &cue : all)
            cue.voice = voice;
        return all;
    }
};

struct Mixed {
    Numbers sound;
    std::vector<float> seen;
    std::vector<uint8_t> depths;
};

Mixed mixOn(Finish &finish, const Format &format, int64_t most, uint64_t seed = 1)
{
    Random random(seed);
    Mixed all;
    while (int64_t(all.depths.size()) < most && !finish.over()) {
        const size_t had = all.depths.size(), channels = format.channels;
        const int64_t wanted = std::min<int64_t>(most - int64_t(had), 1 + random.below(random.below(2) ? 100 : 4096));
        all.depths.resize(had + size_t(wanted));
        all.sound.resize(all.depths.size() * channels);
        all.seen.resize(all.sound.size());
        const Finish::Piece piece = finish.mix(&all.sound[had * channels], &all.depths[had], &all.seen[had * channels], wanted);
        all.depths.resize(had + size_t(piece.frames));
        all.sound.resize(all.depths.size() * channels);
        all.seen.resize(all.sound.size());
        if (piece.frames == 0)
            std::this_thread::yield();
    }
    return all;
}

Mixed whole(const std::vector<Cue> &row, const Treatment &treatment = {}, int64_t most = kNever, int64_t from = 0, uint64_t seed = 1)
{
    const Format format = of(row[0].deck->format().rate, row[0].deck->format().channels);
    Finish finish(format, format.rate / 2);
    finish.begin(row, from, treatment);
    return mixOn(finish, format, most, seed);
}

Treatment lifting(const Format &format) { return { .lift = std::make_shared<const Lift>(format) }; }

// How strong a tone is in one channel of a piece of sound.
double strength(const Numbers &sound, uint32_t rate, uint32_t channels, uint32_t channel, double frequency, double from, double seconds)
{
    double a = 0.0, b = 0.0, all = 0.0;
    const auto count = int64_t(seconds * rate);
    for (int64_t i = 0; i < count; ++i) {
        const double t = from + double(i) / rate, weight = 0.5 - 0.5 * std::cos(kTurn * double(i) / double(count));
        const double value = sound[size_t((int64_t(from * rate) + i) * channels + channel)] * weight;
        a += value * std::sin(kTurn * frequency * t), b += value * std::cos(kTurn * frequency * t), all += weight;
    }
    return 2.0 * std::hypot(a, b) / all;
}

double decibels(double one, double other) { return 20.0 * std::log10(one / other); }

void checkSame(const Numbers &got, const Numbers &wanted)
{
    CHECK_SAME(got.size(), wanted.size());
    const auto unlike = std::mismatch(got.begin(), got.end(), wanted.begin()).first - got.begin();
    const Case at("the first number that is another one: " + std::to_string(unlike));
    CHECK(unlike == int64_t(got.size()));
}

} // namespace

TEST(the_line_says_how_high_the_leading_voice_sings)
{
    for (const uint32_t rate : { 22050u, 44100u, 48000u, 96000u })
        for (const uint32_t channels : { 1u, 2u }) {
            const Case at(std::to_string(rate) + " Hz, " + std::to_string(channels));
            const VoiceLine line(lineOf(rate, channels, made(rate, channels, 12.0)));
            const double good = right(line, 12.0);
            note(shown(good, 1) + " % of the places");
            CHECK(good > 95.0);
            // It does not waver from note to note, though it breathes after each.
            for (double t = 1.0; t < 11.0; t += 0.02)
                CHECK(std::abs(line.at(t + 0.1).sure - line.at(t).sure) < 0.15);
        }
}

TEST(a_voice_that_is_spread_wide_has_a_line_too)
{
    CHECK(right(VoiceLine(lineOf(48000, 2, made(48000, 2, 12.0, { .wide = 1.0 }))), 12.0) > 90.0);
}

TEST(a_voice_in_loud_noise_keeps_its_way)
{
    Random random(12);
    Numbers sound = made(48000, 2, 12.0);
    for (size_t i = 0; i < sound.size(); i += 2) {
        const double noise = 1.4 * (random.unit() - 0.5);
        sound[i] += noise, sound[i + 1] += noise;
    }
    const VoiceLine line(lineOf(48000, 2, sound));
    int all = 0, good = 0;
    for (double t = 0.1; t < 11.8; t += 0.02)
        if (const double in = std::fmod(t, kNote); in > 0.06 && in < kNote - 0.16)
            ++all, good += std::abs(12.0 * std::log2(std::max(line.at(t).height, 1.0) / sungAt(t))) < 0.5 ? 1 : 0;
    note(shown(100.0 * good / all, 1) + " % of the places");
    CHECK(good > 0.64 * all);
}

TEST(a_voice_is_told_from_a_chord_that_stands_in_the_middle_with_it)
{
    Numbers sound = made(48000, 2, 12.0);
    for (size_t i = 0; i < sound.size(); i += 2) {
        const double t = double(i / 2) / 48000.0;
        double chord = 0.0;
        for (const double note_ : { 130.8, 164.8, 196.0 })
            for (int h = 1; h <= 12; ++h)
                chord += 0.014 * std::sin(kTurn * note_ * h * t + h) / std::sqrt(double(h));
        sound[i] += chord, sound[i + 1] += chord;
    }
    const VoiceLine line(lineOf(48000, 2, sound));
    int all = 0, good = 0;
    for (double t = 0.1; t < 11.8; t += 0.02)
        if (const double in = std::fmod(t, kNote); in > 0.06 && in < kNote - 0.16)
            ++all, good += std::abs(12.0 * std::log2(std::max(line.at(t).height, 1.0) / sungAt(t))) < 0.5 ? 1 : 0;
    note(shown(100.0 * good / all, 1) + " % of the places");
    CHECK(good > 0.6 * all);
}

TEST(the_line_is_the_same_however_the_song_is_cut_and_moves_with_its_beginning)
{
    const Numbers song = made(44100, 2, 45.0); // longer than what is open at once
    const std::vector<uint8_t> line = lineOf(44100, 2, song);
    CHECK_SAME(line.size(), size_t(2 * 45 * 50));
    CHECK(line == lineOf(44100, 2, song, 7));
    CHECK(right(VoiceLine(line), 45.0) > 95.0);
    const std::vector<uint8_t> later = lineOf(44100, 2, song, 1, 3.0);
    CHECK_SAME(later.size(), line.size() + 300);
    CHECK(std::all_of(later.begin(), later.begin() + 300, [](uint8_t is) { return is == 0; }));
    CHECK(std::equal(line.begin(), line.end(), later.begin() + 300));
    // Silence has none.
    const std::vector<uint8_t> none = lineOf(48000, 2, Numbers(96000 * 2, 0.0));
    CHECK(std::all_of(none.begin(), none.end(), [](uint8_t is) { return is == 0; }));
    CHECK(VoiceLine(none).at(1.0).sure == 0.0 && VoiceLine({}).at(1.0).sure == 0.0);
}

namespace {

// A beat every half second, four to a bar, and in every bar the same loud melody of a horn in the middle. Over it a softer
// voice that never sings a bar twice.
struct Playing {
    Numbers sound;
    Onsets onsets;
    BeatMap map;
};
constexpr double kBar = 2.0;

double hornAt(double t) { constexpr double kHorn[] = { 330.0, 392.0, 440.0, 392.0 }; return kHorn[size_t(std::fmod(t, kBar) / 0.5)]; }

Playing band(double seconds)
{
    Playing all;
    double voice = 0.0, horn = 0.0;
    for (int64_t i = 0; i < int64_t(seconds * 48000.0); ++i) {
        const double t = double(i) / 48000.0, high = sungAt(t);
        voice += (high > 0.0 ? high : 200.0) / 48000.0, horn += hornAt(t) / 48000.0;
        double is = 0.0;
        for (int h = 1; h <= 10; ++h)
            is += (high > 0.0 ? 0.03 * std::sin(kTurn * voice * h + h * h) / h : 0.0) + 0.06 * std::sin(kTurn * horn * h + h) / h;
        all.sound.push_back(is + 0.02 * std::sin(kTurn * 415.3 * t)), all.sound.push_back(is + 0.02 * std::sin(kTurn * 622.3 * t));
    }
    for (auto &one : all.onsets.jumps)
        one.assign(size_t(seconds * Onsets::kPerSecond), 0.01f);
    for (int beat = 0; beat * 0.5 < seconds; ++beat) {
        all.map.beats.push_back({ beat * 0.5, 8.0, beat % 4 });
        all.onsets.jumps[size_t(beat % 4 == 0 ? 0 : beat % 2 ? 1 : 2)][size_t(beat) * 100] = 1.0f;
    }
    return all;
}

std::vector<uint8_t> lineOf(const Playing &band, bool beats, const std::atomic<bool> &stop = kNoStop)
{
    VoiceFinder finder(stop);
    finder.begin(of(48000, 2), 0.0);
    finder.feed(band.sound.data(), int64_t(band.sound.size() / 2));
    beats ? finder.finish(band.onsets, band.map) : finder.finish({}, {});
    return finder.line();
}

} // namespace

TEST(places_alike_lie_where_the_beats_and_the_hits_are_the_same)
{
    // Two bars of one kind and two of another, by turns. Only every other beat is hit in another place there, so of the ones
    // between them what lies around them has to say it.
    Onsets onsets;
    for (auto &one : onsets.jumps)
        one.assign(200 * 80, 0.0f);
    BeatMap map;
    for (int beat = 0; beat < 160; ++beat) {
        map.beats.push_back({ beat * 0.5, 8.0, beat % 4 });
        const bool other = beat / 8 % 2 && beat % 2;
        onsets.jumps[0][size_t(beat) * 100 + (other ? 50 : 0)] = 1.0f, onsets.jumps[1][size_t(beat) * 100 + (other ? 25 : 75)] = 1.0f;
    }
    const Alike alike(onsets, map, kNoStop);
    std::array<double, Alike::kMost> where {};
    int all = 0, good = 0;
    for (double t = 10.1; t < 70.0; t += 0.37) {
        if (const double in = std::fmod(t, 4.0); in < 1.5 || in > 2.5) // what lies around it is of one kind
            continue;
        const size_t many = alike.of(t, where);
        CHECK(many >= 5);
        for (size_t i = 0; i < many && i < 5; ++i) {
            ++all, good += int(where[i] / 4.0) % 2 == int(t / 4.0) % 2;
            CHECK(std::abs(where[i] - t) > 1.0);
            CHECK(std::abs(std::remainder(where[i] - t, 0.5)) < 1e-6); // as far behind its beat
        }
    }
    CHECK_SAME(good, all);
    CHECK_SAME(alike.of(-0.1, where) + alike.of(79.6, where), size_t(0)); // no beat before it, or none behind
    // Where all beats are alike, the ones right beside it are no other place.
    Onsets even;
    for (auto &one : even.jumps)
        one.assign(200 * 80, 0.0f);
    for (size_t beat = 0; beat < 160; ++beat)
        even.jumps[0][beat * 100] = 1.0f;
    const Alike same(even, map, kNoStop);
    for (size_t i = 0, many = same.of(40.2, where); i < many; ++i)
        CHECK(std::abs(where[i] - 40.2) > 1.2);
    CHECK_SAME(same.of(40.2, where), Alike::kMost);
    // Too few beats, no beats, no sound, and an end that was asked for.
    BeatMap few = map;
    few.beats.resize(18);
    CHECK_SAME(Alike(onsets, few, kNoStop).of(3.0, where) + Alike(onsets, {}, kNoStop).of(3.0, where) + Alike({}, map, kNoStop).of(3.0, where), size_t(0));
    const std::atomic<bool> stop { true };
    CHECK_SAME(Alike(onsets, map, stop).of(20.0, where), size_t(0));
}

TEST(a_voice_is_found_under_a_louder_melody_that_comes_again_in_every_bar)
{
    const Playing all = band(40.0);
    const auto share = [](const VoiceLine &line, const auto &heightAt) {
        int places = 0, good = 0;
        for (double t = 1.0; t < 39.0; t += 0.02)
            if (const double in = std::fmod(t, kNote); in > 0.06 && in < kNote - 0.16)
                ++places, good += std::abs(12.0 * std::log2(std::max(line.at(t).height, 1.0) / heightAt(t))) < 0.5 ? 1 : 0;
        return 100.0 * good / places;
    };
    const VoiceLine with(lineOf(all, true)), without(lineOf(all, false));
    note("the voice with the beats " + shown(share(with, sungAt)) + " %, without " + shown(share(without, sungAt)) + "; the horn " + shown(share(without, hornAt)));
    CHECK(share(with, sungAt) > 90.0);
    CHECK(share(without, sungAt) < 60.0);
    const std::atomic<bool> stop { true };
    lineOf(all, true, stop); // it ends, and nobody asks for what it found
}

TEST(where_nobody_sings_the_line_is_less_sure)
{
    Numbers sound = made(48000, 2, 24.0);
    const Numbers others = made(48000, 2, 24.0, { .voice = false });
    sound.insert(sound.end(), others.begin(), others.end());
    const VoiceLine line(lineOf(48000, 2, sound));
    double sung = 0.0, not_ = 0.0;
    for (double t = 2.0; t < 22.0; t += 0.1)
        sung += line.at(t).sure / 200.0, not_ += line.at(t + 24.0).sure / 200.0;
    note(shown(sung, 2) + " and " + shown(not_, 2));
    CHECK(sung > 0.9);
    CHECK(not_ < 0.6 * sung);
}

TEST(a_singer_is_looked_for_in_his_own_range)
{
    // A low voice, and now and then a whistle far above it that is as clear.
    Numbers sound;
    double low = 0.0, whistle = 0.0;
    constexpr double kLow[] = { 110.0, 123.5, 130.8, 98.0 };
    const auto lowAt = [&](double t) { return kLow[size_t(t / 0.5) % 4]; };
    const auto whistles = [](double t) { return std::fmod(t, 5.0) > 4.0; };
    for (int64_t i = 0; i < 48000 * 30; ++i) {
        const double t = double(i) / 48000.0;
        low += lowAt(t) / 48000.0, whistle += 740.0 / 48000.0;
        double is = 0.0;
        for (int h = 1; h <= 12; ++h)
            is += 0.05 * std::sin(kTurn * low * h + h * h) / h + (whistles(t) ? 0.022 * std::sin(kTurn * whistle * h + h) / h : 0.0);
        sound.push_back(is), sound.push_back(is);
    }
    const VoiceLine line(lineOf(48000, 2, sound));
    int all = 0, good = 0;
    for (double t = 1.0; t < 29.0; t += 0.02)
        if (whistles(t) && std::fmod(t, 0.5) > 0.06 && std::fmod(t, 0.5) < 0.44)
            ++all, good += std::abs(12.0 * std::log2(std::max(line.at(t).height, 1.0) / lowAt(t))) < 0.6;
    note(shown(100.0 * good / all) + " % while it whistles");
    CHECK(good > 0.9 * all);
}

TEST(a_voice_that_never_changes_has_its_own_height_and_not_the_lowest_one)
{
    for (const double height : { 110.0, 220.0, 300.0, 500.0, 700.0 }) {
        const Case at(shown(height, 0) + " Hz");
        Numbers sound;
        for (int64_t i = 0; i < 48000 * 6; ++i) {
            double is = 0.0;
            for (int h = 1; h <= 8; ++h)
                is += 0.05 * std::sin(kTurn * height * h * double(i) / 48000.0) / h;
            sound.push_back(is), sound.push_back(is);
        }
        const VoiceLine line(lineOf(48000, 2, sound));
        for (double t = 0.5; t < 5.5; t += 0.1)
            CHECK(std::abs(12.0 * std::log2(std::max(line.at(t).height, 1.0) / height)) < 0.4);
    }
}

TEST(a_song_longer_than_what_is_open_has_a_line_to_its_end)
{
    // Thirteen minutes, at a low rate, and the same half minute again and again.
    const Numbers part = made(8000, 1, 30.0 * kNote);
    VoiceFinder finder(kNoStop);
    finder.begin(of(8000, 1), 0.0);
    constexpr int kTimes = 44;
    for (int i = 0; i < kTimes; ++i)
        finder.feed(part.data(), int64_t(part.size()));
    finder.finish({}, {});
    const VoiceLine line(finder.line());
    CHECK_SAME(finder.line().size(), size_t(2 * kTimes * 18 * 50));
    for (const double later : { 0.0, 39.0 * 18.0, 43.0 * 18.0 }) {
        note(shown(right(line, 18.0, later)) + " %");
        CHECK(right(line, 18.0, later) > 90.0);
    }
}

TEST(a_long_song_that_is_stopped_is_not_decided_first)
{
    // What is open is decided while the song still comes in, every twelve minutes. Nobody may have to wait for that.
    const Numbers part = made(8000, 1, 30.0 * kNote);
    const auto lengthOf = [&](bool stopped) {
        const std::atomic<bool> stop { stopped };
        VoiceFinder finder(stop);
        finder.begin(of(8000, 1), 0.0);
        for (int i = 0; i < 41; ++i)
            finder.feed(part.data(), int64_t(part.size()));
        return finder.line().size();
    };
    CHECK_SAME(lengthOf(false), size_t(2 * 12 * 60 * 50));
    CHECK_SAME(lengthOf(true), size_t(0));
}

TEST(a_song_whose_parts_have_two_rates_has_one_line)
{
    const Numbers one = made(44100, 2, 12.0), two = made(48000, 2, 12.0);
    VoiceFinder finder(kNoStop);
    finder.begin(of(44100, 2), 0.0);
    finder.feed(one.data(), int64_t(one.size() / 2));
    finder.begin(of(48000, 2), 12.0);
    finder.feed(two.data(), int64_t(two.size() / 2));
    finder.finish({}, {});
    const VoiceLine line(finder.line());
    CHECK_SAME(finder.line().size(), size_t(2 * 24 * 50));
    CHECK(right(line, 12.0) > 95.0 && right(line, 12.0, 12.0) > 95.0);
}

TEST(measuring_a_song_finds_its_line)
{
    const Bytes song = wav(48000, 2, made(48000, 2, 12.0));
    MemoryReader reader(song);
    const auto found = measure(reader, 10, kNoStop);
    CHECK(found.has_value());
    CHECK_SAME(found->voice.size(), size_t(2 * 12 * 50));
    CHECK(right(VoiceLine(found->voice), 12.0) > 95.0);
    CHECK_SAME(kMeasuredBy > 6, true); // what was kept before that has no line, or a worse one
}

TEST(what_lies_on_the_voices_overtones_is_raised_and_what_lies_beside_them_a_little)
{
    const double height = VoiceLine::heightOf(1.0 + std::round(72.0 * std::log2(300.0 / VoiceLine::kLowest)));
    for (const uint32_t rate : { 44100u, 48000u, 96000u }) {
        const Case at(std::to_string(rate) + " Hz");
        // In the middle the voice's third overtone; half way to the next one something else. On the left alone its fifth.
        const double third = 3.0 * height, beside = 3.5 * height, fifth = 5.0 * height;
        Numbers sound;
        for (int64_t i = 0; i < int64_t(rate) * 3; ++i) {
            const double t = double(i) / rate, middle = 0.02 * std::sin(kTurn * third * t) + 0.02 * std::sin(kTurn * beside * t);
            sound.push_back(middle + 0.02 * std::sin(kTurn * fifth * t)), sound.push_back(middle);
        }
        const Row row({ wav(rate, 2, sound) });
        const Mixed plain = whole(row.cues), lifted = whole(row.with(steady(height, 3.0)), lifting(of(rate, 2)));
        const auto gain = [&](double frequency, uint32_t channel) {
            return decibels(strength(lifted.sound, rate, 2, channel, frequency, 1.0, 1.0), strength(plain.sound, rate, 2, channel, frequency, 1.0, 1.0));
        };
        note(shown(gain(third, 0), 2) + ", " + shown(gain(beside, 0), 2) + ", " + shown(gain(fifth, 0), 2) + " dB");
        // A little is lost at the edges of what counts as the overtone.
        CHECK(std::abs(gain(third, 0) - Lift::kMore) < 0.5 && std::abs(gain(third, 1) - Lift::kMore) < 0.5);
        CHECK(std::abs(gain(beside, 0) - Lift::kSteady) < 0.3 && std::abs(gain(beside, 1) - Lift::kSteady) < 0.3);
        // What stands on one side gets that side's part only: three tenths of what is added.
        CHECK(std::abs(gain(fifth, 0) - decibels(1.0 + 0.3 * (std::pow(10.0, Lift::kMore / 20.0) - 1.0), 1.0)) < 0.5);
        // Half as sure, half of that is added.
        const Mixed half = whole(row.with(steady(height, 3.0, 0.5)), lifting(of(rate, 2)));
        const double is = decibels(strength(half.sound, rate, 2, 0, third, 1.0, 1.0), strength(plain.sound, rate, 2, 0, third, 1.0, 1.0));
        CHECK(std::abs(is - decibels(0.5 * (std::pow(10.0, Lift::kMore / 20.0) + std::pow(10.0, Lift::kSteady / 20.0)), 1.0)) < 0.5);
    }
}

TEST(a_voice_in_a_channel_of_its_own_and_a_song_in_mono_are_raised_whole)
{
    const double height = VoiceLine::heightOf(120.0), third = 3.0 * height;
    for (const uint32_t channels : { 1u, 6u }) {
        Numbers sound;
        for (int64_t i = 0; i < 48000 * 3; ++i)
            for (uint32_t c = 0; c < channels; ++c)
                sound.push_back(channels == 1 || c == 2 || c == 4 ? 0.03 * std::sin(kTurn * third * double(i) / 48000.0) : 0.0);
        const Row row({ wav(48000, channels, sound) });
        const Mixed plain = whole(row.cues), lifted = whole(row.with(steady(height, 3.0)), lifting(of(48000, channels)));
        const auto gain = [&](uint32_t channel) {
            return decibels(strength(lifted.sound, 48000, channels, channel, third, 1.0, 1.0), strength(plain.sound, 48000, channels, channel, third, 1.0, 1.0));
        };
        CHECK(std::abs(gain(channels == 1 ? 0 : 2) - Lift::kMore) < 0.5);
        if (channels == 6)
            CHECK(std::abs(gain(4)) < 0.01); // nobody sings behind the listener
    }
}

TEST(the_lift_does_not_follow_how_loud_the_music_is)
{
    const Numbers song = made(48000, 2, 4.0);
    Numbers soft = song;
    for (double &value : soft)
        value *= 0.125;
    const Voice voice = std::make_shared<const VoiceLine>(lineOf(48000, 2, song));
    const Row one({ wav(48000, 2, song) }), other({ wav(48000, 2, soft) });
    const Numbers loud = whole(one.with(voice), lifting(of(48000, 2))).sound, quiet = whole(other.with(voice), lifting(of(48000, 2))).sound;
    CHECK_SAME(loud.size(), quiet.size());
    for (size_t i = 0; i < loud.size(); ++i)
        CHECK(std::abs(loud[i] * 0.125 - quiet[i]) < 1e-9);
}

TEST(the_visualizers_hear_the_song_as_it_is_with_and_without_an_equalizer)
{
    const Bytes song = wav(44100, 2, made(44100, 2, 4.0));
    const Row row({ song });
    const Format format = of(44100, 2);
    const Voice voice = std::make_shared<const VoiceLine>(lineOf(44100, 2, made(44100, 2, 4.0)));
    Curve curve;
    CHECK(!curve.draw({ .sliders = { 6.0, 0.0, -4.0, 0.0, 3.0, 0.0, 0.0, 5.0, 0.0, -6.0 } }).failed());
    const auto equalizer = std::make_shared<const Equalizer>(curve, 44100);
    for (const bool curved : { false, true }) {
        const Case at(curved ? "with an equalizer" : "without one");
        Treatment plain, lifted = lifting(format);
        if (curved)
            plain.equalizer = lifted.equalizer = equalizer;
        const Mixed is = whole(row.with(voice), lifted), was = whole(row.cues, plain);
        CHECK_SAME(is.seen.size(), was.seen.size());
        for (size_t i = 0; i < is.seen.size(); ++i)
            CHECK(std::abs(is.seen[i] - was.seen[i]) < 1e-6f);
        double unlike = 0.0;
        for (size_t i = 0; i < is.sound.size(); ++i)
            unlike = std::max(unlike, std::abs(is.sound[i] - was.sound[i]));
        CHECK(unlike > 0.02); // the ear does not
    }
}

TEST(a_song_without_a_line_stays_as_it_is_to_the_last_bit)
{
    const Row row({ wav(48000, 2, made(48000, 2, 3.0)) });
    const Mixed is = whole(row.cues, lifting(of(48000, 2))), was = whole(row.cues);
    checkSame(is.sound, was.sound);
    CHECK(is.depths == was.depths && is.seen == was.seen);
    // And where nobody sings nothing is said to be changed.
    CHECK(std::none_of(is.depths.begin(), is.depths.end(), [](uint8_t depth) { return depth == kAltered; }));
}

TEST(a_lifted_place_sounds_the_same_from_wherever_one_comes_to_it)
{
    for (const uint32_t rate : { 44100u, 96000u }) {
        const Case at(std::to_string(rate) + " Hz");
        const Format format = of(rate, 2);
        const Numbers song = made(rate, 2, 5.0);
        const Row row({ wav(rate, 2, song), wav(rate, 2, made(rate, 2, 2.0, {}, 5.0)) });
        const Voice voice = std::make_shared<const VoiceLine>(lineOf(rate, 2, song));
        const std::vector<Cue> cues = row.with(voice);
        const Treatment treatment = lifting(format);
        const Numbers all = whole(cues, treatment).sound;
        checkSame(whole(cues, treatment, kNever, 0, 5).sound, all); // cut in other pieces
        // Steps back, again and again.
        Random random(rate);
        Finish finish(format, rate / 2);
        finish.begin(cues, 0, treatment);
        Numbers again;
        while (!finish.over()) {
            const Mixed piece = mixOn(finish, format, 1 + random.below(rate / 2), 3);
            again.insert(again.end(), piece.sound.begin(), piece.sound.end());
            if (finish.over())
                break;
            const int64_t place = int64_t(again.size() / 2), back = std::max<int64_t>(place - random.below(rate / 3), 0);
            finish.back(back);
            again.resize(size_t(back) * 2);
        }
        checkSame(again, all);
        // Behind a jump its blocks lie elsewhere, and what it adds is nearly the same.
        const int64_t jump = 2 * int64_t(rate) + 17;
        const Numbers behind = whole(cues, treatment, rate, jump).sound;
        const Numbers plain = whole(row.cues).sound;
        double off = 0.0, added = 0.0;
        for (size_t i = 0; i < behind.size(); ++i)
            off += std::pow(behind[i] - all[size_t(jump) * 2 + i], 2.0), added += std::pow(all[size_t(jump) * 2 + i] - plain[size_t(jump) * 2 + i], 2.0);
        note(shown(10.0 * std::log10(off / added), 1) + " dB off behind a jump");
        CHECK(off < 0.02 * added);
        // Switched on under way, and off again.
        Finish other(format, rate / 2);
        other.begin(row.cues, 0);
        mixOn(other, format, 2 * int64_t(rate));
        const int64_t place = 2 * int64_t(rate) - 5000;
        CHECK(other.change(cues, treatment));
        other.back(place);
        const Numbers on = mixOn(other, format, rate / 2).sound;
        for (size_t i = 0; i < on.size(); ++i)
            CHECK(std::abs(on[i] - all[size_t(place) * 2 + i]) < 1e-9);
        CHECK(other.change(row.cues));
        other.back(place + 9000);
        const Numbers gone = mixOn(other, format, rate / 2).sound;
        for (size_t i = 0; i < gone.size(); ++i)
            CHECK(std::abs(gone[i] - plain[size_t(place + 9000) * 2 + i]) < 1e-9);
    }
}

TEST(another_line_holds_from_the_place_where_it_becomes_known)
{
    const Format format = of(48000, 2);
    const Row row({ wav(48000, 2, made(48000, 2, 4.0)) });
    const Voice one = steady(220.0, 4.0), two = std::make_shared<const VoiceLine>(lineOf(48000, 2, made(48000, 2, 4.0)));
    const Treatment treatment = lifting(format);
    const Numbers wanted = whole(row.with(two), treatment).sound;
    Finish finish(format, 24000);
    finish.begin(row.with(one), 0, treatment);
    mixOn(finish, format, 96000);
    CHECK(finish.change(row.with(two), treatment));
    finish.back(90000);
    const Numbers got = mixOn(finish, format, 48000).sound;
    for (size_t i = 0; i < got.size(); ++i)
        CHECK(std::abs(got[i] - wanted[90000 * 2 + i]) < 1e-9);
}

TEST(a_part_of_a_song_goes_by_the_songs_own_seconds)
{
    const Format format = of(48000, 2);
    const Row row({ wav(48000, 2, made(48000, 2, 3.0)) });
    std::vector<uint8_t> late(2 * 100, 0); // two seconds in which nobody sings, then one note
    late.insert(late.end(), { 100, 255 });
    for (int i = 0; i < 199; ++i)
        late.insert(late.end(), { 100, 255 });
    const auto voice = std::make_shared<const VoiceLine>(late);
    std::vector<Cue> cues = row.with(voice);
    const Numbers first = whole(cues, lifting(format), 48000).sound;
    cues[0].since = 2.0; // it is the song's second part
    const Numbers second = whole(cues, lifting(format), 48000).sound;
    CHECK(!std::equal(second.begin(), second.end(), first.begin()));
}

TEST(the_engine_raises_the_voice_of_a_song_that_was_measured)
{
    const Numbers sound = made(48000, 2, 4.0);
    const Bytes song = wav(48000, 2, sound);
    const auto play = [&](bool voice, const std::vector<uint8_t> &line) {
        Player player;
        player.engine.command({ ++player.number, Kind::Track, 1, 0, Player::reading(song), 1.0, false, {}, 0, {}, {}, {}, line });
        player.sound({ .voice = voice });
        player.send(Kind::Play);
        player.run(48000 * 2);
        CHECK(player.state().wishes.voice == voice);
        return player.run(48000);
    };
    const std::vector<uint8_t> line = lineOf(48000, 2, sound);
    const Bytes off = play(false, line), unknown = play(true, {}), on = play(true, line);
    CHECK(off == unknown && on != off);
    const auto numbers = [](const Bytes &bytes) {
        Numbers all(bytes.size() / 4);
        for (size_t i = 0; i < all.size(); ++i) {
            float value = 0.0f;
            std::memcpy(&value, bytes.data() + 4 * i, 4);
            all[i] = value;
        }
        return all;
    };
    // The bass, where no voice is, is softer by what makes room for it.
    const double less = decibels(strength(numbers(on), 48000, 2, 1, 60.0, 0.0, 1.0), strength(numbers(off), 48000, 2, 1, 60.0, 0.0, 1.0));
    note(shown(less, 2) + " dB beside the voice");
    CHECK(std::abs(less + Lift::kQuieter) < 0.05);
}

namespace {

constexpr double kGoes = 4.0; // seconds from one line to another one

// A song that is one number all the time. No overtone lies there, so what comes out is its level.
Bytes still(uint32_t rate, double seconds) { return wav(rate, 2, Numbers(size_t(2 * seconds * rate), 0.25)); }

const double kSofter = std::pow(10.0, -Lift::kQuieter / 20.0);

// How soft a song is that has gone over to its first line for so long.
double softAt(double second)
{
    return std::pow(kSofter, 0.5 - 0.5 * std::cos(kPi * std::clamp(second / kGoes, 0.0, 1.0)));
}

std::vector<Cue> wished(std::vector<Cue> row, const std::vector<Voice> &voices)
{
    for (size_t i = 0; i < row.size(); ++i)
        row[i].voice = voices[i], row[i].softer = kSofter, row[i].lifts = row[i].begun = true;
    return row;
}

std::vector<double> levels(const Numbers &sound)
{
    std::vector<double> all;
    for (size_t i = 0; i < sound.size(); i += 2)
        all.push_back(sound[i] / 0.25);
    return all;
}

double steepest(const std::vector<double> &level, size_t from)
{
    double most = 0.0;
    for (size_t i = from + 1; i < level.size(); ++i)
        most = std::max(most, std::abs(level[i] - level[i - 1]));
    return most;
}

} // namespace

TEST(a_line_that_comes_while_its_song_is_heard_is_gone_over_to_slowly)
{
    for (const uint32_t rate : { 48000u, 44100u }) {
        const Case at(std::to_string(rate) + " Hz");
        const Format format = of(48000, 2);
        const Treatment treatment {}; // the level alone
        Row row({ still(rate, 14.0) });
        if (rate != 48000)
            row.cues[0].filter = std::make_shared<const RateFilter>(rate, 48000);
        const Voice line = steady(300.0, 14.0);
        Finish finish(format, format.rate / 2);
        finish.begin(wished(row.cues, { nullptr }), 0, treatment);
        Mixed all = mixOn(finish, format, 48000);
        CHECK(!finish.change(wished(row.cues, { line }), treatment)); // nothing that is there already is mixed again
        const Mixed rest = mixOn(finish, format, 48000 * 6, 5);
        all.sound.insert(all.sound.end(), rest.sound.begin(), rest.sound.end());
        const std::vector<double> level = levels(all.sound);
        // It begins no later than what was mixed ahead, and is then just this long.
        size_t begins = 48000;
        while (begins < level.size() && level[begins] > 0.99999)
            ++begins;
        note("begins " + shown((double(begins) - 48000.0) / 48.0, 0) + " ms behind it");
        CHECK(begins < size_t(48000 * 1.2));
        double off = 1.0;
        for (double since = 0.0; since < 0.2; since += 0.0002) { // so far it may lie before what can be seen of it
            double most = 0.0;
            for (size_t i = begins; i < level.size(); i += 480)
                most = std::max(most, std::abs(level[i] - softAt(double(i - begins) / 48000.0 + since)));
            off = std::min(off, most);
        }
        note(shown(off, 6) + " beside the way it should go");
        CHECK(off < 2e-4);
        CHECK(steepest(level, 4800) < 1e-4);
        CHECK(std::abs(level.back() - kSofter) < 1e-5);
        // The Visualizers see nothing of it.
        for (size_t i = 9600; i < rest.seen.size(); ++i)
            CHECK(std::abs(rest.seen[i] - 0.25f) < 1e-5f);
        // Going back into it brings the same numbers again.
        finish.warm(48000 * 7 - 20000);
        const int64_t back = 48000 * 7 - 20000;
        finish.back(back);
        const Mixed again = mixOn(finish, format, 20000, 9);
        for (size_t i = 0; i < again.sound.size(); ++i)
            CHECK(again.sound[i] == all.sound[size_t(back) * 2 + i]);
    }
}

TEST(another_line_or_none_is_gone_over_to_slowly_too)
{
    const Format format = of(48000, 2);
    const Treatment treatment = lifting(format);
    const Row row({ wav(48000, 2, made(48000, 2, 24.0)) });
    const auto from = [&](const Voice &first, const std::vector<std::pair<int, Voice>> &then) {
        Finish finish(format, format.rate / 2);
        for (const Cue &cue : row.cues)
            cue.deck->seek(0);
        finish.begin(wished(row.cues, { first }), 0, treatment);
        Numbers all;
        int second = 0;
        const auto mixTo = [&](int until) {
            const Mixed piece = mixOn(finish, format, int64_t(until - second) * 48000);
            all.insert(all.end(), piece.sound.begin(), piece.sound.end()), second = until;
        };
        for (const auto &[when, voice] : then) {
            mixTo(when);
            CHECK(!finish.change(wished(row.cues, { voice }), treatment));
        }
        mixTo(20);
        return all;
    };
    const auto unlike = [](const Numbers &a, const Numbers &b, int first, int last) {
        double most = 0.0;
        for (size_t i = size_t(first) * 96000; i < size_t(last) * 96000; ++i)
            most = std::max(most, std::abs(a[i] - b[i]));
        return most;
    };
    const Voice one = steady(300.0, 24.0), same = steady(300.0, 24.0), other = steady(420.0, 24.0);
    const Numbers off = from(nullptr, {}), on = from(one, {}), onOther = from(other, {});
    CHECK(unlike(off, on, 1, 20) > 0.005 && unlike(on, onOther, 1, 20) > 0.005);
    // The same line from another measurement: between the two the voice does not sag.
    CHECK(unlike(from(one, { { 3, same } }), on, 0, 20) < 1e-9);
    // Another line, and none.
    CHECK(unlike(from(one, { { 3, other } }), on, 0, 3) == 0.0 && unlike(from(one, { { 3, other } }), onOther, 9, 20) < 1e-9);
    CHECK(unlike(from(one, { { 3, nullptr } }), off, 9, 20) < 1e-12);
    // One that comes while it is still under way to another one waits for its turn, and only the newest one does.
    const Numbers three = from(nullptr, { { 3, one }, { 4, other }, { 5, nullptr } }), last = from(nullptr, { { 3, one }, { 4, nullptr } });
    CHECK(unlike(three, last, 0, 20) < 1e-12);
    CHECK(unlike(three, off, 13, 20) < 1e-12);
    CHECK(unlike(from(nullptr, { { 3, one }, { 4, other } }), onOther, 13, 20) < 1e-9);
}

TEST(songs_meet_without_a_step_while_one_of_them_goes_over_to_its_line)
{
    const Format format = of(48000, 2);
    const Treatment treatment {}; // the level alone
    const Voice line = steady(300.0, 8.0);
    for (const uint32_t second : { 48000u, 44100u })
        for (const bool isKnown : { false, true }) {
            const Case at(std::to_string(second) + " Hz, the next one " + (isKnown ? "with" : "without") + " a line");
            Row row({ still(48000, 4.0), still(second, 4.0) });
            if (second != 48000)
                row.cues[1].filter = std::make_shared<const RateFilter>(second, 48000);
            // A filter that begins has an edge of its own. What the lines do is seen against the same songs without any.
            const std::vector<double> plain = levels(whole(wished(row.cues, { nullptr, nullptr }), treatment, 48000 * 7).sound);
            for (const Cue &cue : row.cues)
                cue.deck->seek(0);
            Finish finish(format, format.rate / 2);
            finish.begin(wished(row.cues, { nullptr, isKnown ? line : nullptr }), 0, treatment);
            Mixed all = mixOn(finish, format, 48000 * 2);
            finish.change(wished(row.cues, { line, isKnown ? line : nullptr }), treatment);
            const Mixed rest = mixOn(finish, format, 48000 * 5);
            all.sound.insert(all.sound.end(), rest.sound.begin(), rest.sound.end());
            std::vector<double> level = levels(all.sound);
            CHECK_SAME(level.size(), plain.size());
            for (size_t i = 0; i < level.size(); ++i)
                level[i] = plain[i] > 0.1 ? level[i] / plain[i] : level[i - 1];
            note(shown(steepest(level, 4800), 5) + " from frame to frame");
            CHECK(steepest(level, 4800) < 0.004);
            CHECK(std::abs(level.back() - (isKnown ? kSofter : 1.0)) < 1e-4);
            // Neither gets more than it has: at the join it is the softer one of the two.
            CHECK(level[48000 * 4] < softAt(1.2) + 1e-3);
        }
}

TEST(a_song_of_two_parts_goes_over_to_its_line_as_one)
{
    const Format format = of(48000, 2);
    const Treatment treatment {}; // the level alone
    const Voice line = steady(300.0, 8.0);
    Bell mixer, control;
    const auto song = std::make_shared<srpss_audio::Song>(1, Player::reading(still(48000, 4.0)));
    const auto rowOf = [&] {
        std::vector<Cue> cues;
        for (int i = 0; i < 2; ++i) {
            const auto deck = std::make_shared<Deck>(song, 0, mixer, control);
            while (!deck->ready())
                std::this_thread::yield();
            cues.push_back({ deck, nullptr, SpeakerMap(deck->format(), deck->format()), 1.0, {} });
        }
        cues[1].since = 4.0;
        return cues;
    };
    const std::vector<Cue> row = rowOf();
    Finish finish(format, format.rate / 2);
    finish.begin(wished(row, { nullptr, nullptr }), 0, treatment);
    Mixed all = mixOn(finish, format, 48000 * 2);
    finish.change(wished(row, { line, line }), treatment);
    const Mixed rest = mixOn(finish, format, 48000 * 5);
    all.sound.insert(all.sound.end(), rest.sound.begin(), rest.sound.end());
    const std::vector<double> level = levels(all.sound);
    note(shown(steepest(level, 4800), 6) + " from frame to frame");
    CHECK(steepest(level, 4800) < 1e-4);
    CHECK(level[size_t(48000 * 4.2)] > kSofter + 0.05 && std::abs(level.back() - kSofter) < 1e-5);
    // And back up, when the line is taken from it.
    const std::vector<Cue> again = rowOf();
    Finish up(format, format.rate / 2);
    up.begin(wished(again, { line, line }), 0, treatment);
    all = mixOn(up, format, 48000 * 2);
    up.change(wished(again, { nullptr, nullptr }), treatment);
    const Mixed then = mixOn(up, format, 48000 * 5);
    all.sound.insert(all.sound.end(), then.sound.begin(), then.sound.end());
    const std::vector<double> rising = levels(all.sound);
    CHECK(steepest(rising, 4800) < 1e-4);
    CHECK(rising[size_t(48000 * 4.2)] < 0.95 && std::abs(rising.back() - 1.0) < 1e-5);
}

TEST(only_the_switch_itself_is_quick)
{
    const Numbers sound = made(48000, 2, 12.0);
    const Bytes song = wav(48000, 2, sound);
    const std::vector<uint8_t> line = lineOf(48000, 2, sound);
    const auto play = [&](bool voice, const std::vector<uint8_t> &known, const auto &then) {
        Player player;
        player.engine.command({ ++player.number, Kind::Track, 1, 0, Player::reading(song), 1.0, false, {}, 0, {}, {}, {}, known });
        player.sound({ .voice = voice });
        then(player, 0);
        player.send(Kind::Play);
        Bytes all;
        for (int half = 1; half <= 20; ++half) {
            const Bytes piece = player.run(24000);
            all.insert(all.end(), piece.begin(), piece.end());
            then(player, half);
        }
        return all;
    };
    const auto learns = [&](Player &player) {
        player.engine.command({ ++player.number, Kind::Measured, 1, 0, nullptr, 1.0, false, {}, 0, {}, {}, {}, line });
    };
    const auto nothing = [](Player &, int) { };
    const Bytes off = play(false, line, nothing), on = play(true, line, nothing);
    const size_t second = 48000 * 8;
    const auto same = [&](const Bytes &a, const Bytes &b, double from, double to) {
        return std::equal(a.begin() + ptrdiff_t(from * double(second)), a.begin() + ptrdiff_t(to * double(second)), b.begin() + ptrdiff_t(from * double(second)));
    };
    // Switched on and off while the song plays, it is there and gone in a moment.
    const Bytes switched = play(false, line, [](Player &player, int half) {
        if (half == 4 || half == 12)
            player.sound({ .voice = half == 4 });
    });
    CHECK(same(switched, off, 0.0, 2.0) && same(switched, on, 2.2, 6.0) && same(switched, off, 6.2, 10.0));
    // Known before anything is heard, it is there from the first frame on.
    CHECK(play(true, {}, [&](Player &player, int half) { if (half == 0) learns(player); }) == on);
    {
        // Also when it has waited for a while, and the first half second lies there already.
        Player player;
        player.engine.command({ ++player.number, Kind::Track, 1, 0, Player::reading(song), 1.0, false, {}, 0, {}, {}, {}, {} });
        player.sound({ .voice = true });
        player.send(Kind::Pause);
        player.run(48000);
        learns(player);
        player.send(Kind::Play);
        const Bytes waited = player.run(48000 * 3);
        CHECK(same(waited, on, 0.0, 3.0));
    }
    // Known only while it plays, it comes slowly.
    const Bytes later = play(true, {}, [&](Player &player, int half) { if (half == 4) learns(player); });
    CHECK(same(later, off, 0.0, 2.0) && !same(later, on, 2.2, 3.0) && !same(later, on, 4.0, 5.0) && same(later, on, 7.0, 10.0));
    // Switched while it is under way, it does not finish that first.
    const Bytes both = play(true, {}, [&](Player &player, int half) {
        if (half == 4)
            learns(player);
        if (half == 6 || half == 8)
            player.sound({ .voice = half == 8 });
    });
    CHECK(same(both, off, 3.2, 4.0) && same(both, on, 4.2, 10.0));
    // So it is while a line goes away.
    const Bytes gone = play(true, line, [&](Player &player, int half) {
        if (half == 4)
            player.engine.command({ ++player.number, Kind::Measured, 1, 0, nullptr, 1.0, false, {}, 0, {}, {}, {}, {} });
        if (half == 6)
            player.sound({ .voice = false });
    });
    CHECK(same(gone, on, 0.0, 2.0) && !same(gone, off, 2.2, 3.0) && same(gone, off, 3.2, 10.0));
}
