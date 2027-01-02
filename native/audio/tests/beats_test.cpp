// The beats of a song, found when it is measured. The songs here are made, so their beats are known to the sample.
#include <array>
#include <atomic>
#include <functional>
#include <stdexcept>
#include <string>
#include <tuple>

#include "../src/io/behind.h"
#include "../src/measure.h"
#include "../src/sound/beats.h"
#include "../src/sound/onsets.h"
#include "numbers.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <pthread.h>
#include <sched.h>
#endif

using namespace srpss_audio;
using namespace test;

namespace {

struct Band {
    std::function<double(double)> tempo = [](double) { return 120.0; }; // beats a minute, at a second
    int bar = 4;
    bool drums = true, bass = true, chords = true;
    bool off = false;         // the snare falls between the beats
    bool six = false;         // in three, and the snare begins every other bar
    double swing = 0.5;       // where between two beats the hat falls
    double loose = 0.0;       // seconds that a player is off
    double noise = 0.0004, level = 1.0;
    double from = 0.0, to = 0.0; // between these seconds there are only chords
};

struct Song {
    Numbers sound, beats; // mono; seconds
};

class Maker {
public:
    Maker(uint32_t rate, double seconds) : rate_(rate), sound_(size_t(seconds * rate)) { }

    // Something that lasts so many seconds, as a function of its own time.
    template <typename Sound> void put(double at, double lasts, const Sound &sound)
    {
        const auto first = int64_t(std::llround(std::max(at, 0.0) * rate_));
        for (int64_t i = 0; i < int64_t(lasts * rate_) && first + i < int64_t(sound_.size()); ++i)
            sound_[size_t(first + i)] += sound(double(i) / rate_);
    }
    void kick(double at)
    {
        put(at, 0.2, [](double t) { return 0.5 * std::sin(kTurn * (48.0 * t + 3.0 * (1.0 - std::exp(-t / 0.02)))) * std::exp(-t / 0.07); });
    }
    void hiss(double at, double level, double fall)
    {
        put(at, 5.0 * fall, [&](double t) { return level * (random_.unit() - 0.5) * std::exp(-t / fall); });
    }
    void note(double at, double lasts, double height, double level, double rise, double fall)
    {
        put(at, lasts, [&](double t) {
            double is = 0.0;
            for (int h = 1; h < 6; ++h)
                is += std::sin(kTurn * height * h * t + h) / h;
            return level * is * std::min({ t / rise, 1.0, (lasts - t) / 0.06 }) * std::exp(-t / fall);
        });
    }

    Numbers sound_of(double level, double noise)
    {
        for (double &is : sound_)
            is = level * (is + 2.0 * noise * (random_.unit() - 0.5));
        return sound_;
    }
    Random random_ { 5 };

private:
    const double rate_;
    Numbers sound_;
};

Song made(const Band &band, double seconds = 60.0, uint32_t rate = 48000)
{
    constexpr std::array<std::array<int, 3>, 4> kChords { { { 0, 4, 7 }, { 9, 12, 16 }, { 5, 9, 12 }, { 7, 11, 14 } } };
    const auto heightOf = [](double from, int note) { return from * std::exp2(note / 12.0); };
    Maker maker(rate, seconds);
    Song song;
    for (double at = 0.31; at < seconds - 0.4; at += 60.0 / band.tempo(at))
        song.beats.push_back(at);
    for (size_t i = 0; i < song.beats.size(); ++i) {
        const double step = 60.0 / band.tempo(song.beats[i]);
        const auto at = [&] { return song.beats[i] + band.loose * (maker.random_.unit() + maker.random_.unit() - 1.0); };
        const int place = int(i) % band.bar;
        const auto &chord = kChords[i / size_t(band.bar) % 4];
        const bool all = song.beats[i] < band.from || song.beats[i] >= band.to;
        if (band.drums && all) {
            const bool low = (place == 0 && !(band.six && i % 6 == 3)) || (place == 2 && band.bar == 4 && !band.off);
            if (low)
                maker.kick(at());
            else if (!band.off && !(band.six && place))
                maker.hiss(at(), 0.5, 0.04);
            if (band.off)
                maker.hiss(at() + step / 2.0, 0.5, 0.04);
            maker.hiss(at(), 0.1, 0.012), maker.hiss(at() + step * band.swing, 0.1, 0.012);
        }
        if (band.bass && all)
            maker.note(at(), 0.8 * step, heightOf(65.4, chord[place % 2 ? 2 : 0] % 12), 0.18, 0.006, 0.3);
        if (band.chords && place == 0)
            for (const int note : chord)
                maker.note(at(), std::min(step * band.bar, 4.0), heightOf(261.6, note), 0.05, 0.01, 1.2);
        if (band.chords && !band.drums && !band.bass && place)
            maker.note(at(), 0.9 * step, heightOf(261.6, chord[size_t(place % 3)]), 0.03, 0.012, 0.5);
    }
    song.sound = maker.sound_of(band.level, band.noise);
    return song;
}

Format of(uint32_t rate, uint32_t channels) { return { rate, channels, usualLayout(channels), SampleType::F32, 32, false }; }

Onsets heard(const Numbers &sound, uint32_t rate = 48000, uint64_t seed = 1, double begins = 0.0)
{
    Random random(seed);
    OnsetFinder finder;
    finder.begin(of(rate, 1), begins);
    for (size_t at = 0; at < sound.size();) {
        const size_t count = std::min(size_t(random.below(9000)) + 1, sound.size() - at);
        finder.feed(sound.data() + at, int64_t(count));
        at += count;
    }
    return finder.finish();
}

BeatMap beatsOf(const Numbers &sound, uint32_t rate = 48000, uint64_t seed = 1, double begins = 0.0) { return findBeats(heard(sound, rate, seed, begins), kNoStop); }

// How many of the beats were found and how many that were found are beats, in hundredths; and the same for the first of each bar.
double right(const Numbers &true_, const BeatMap &map, double within, bool firsts = false, size_t bar = 1)
{
    double hits = 0.0, all = 0.0, found = 0.0;
    for (size_t i = 0; i < true_.size(); i += bar, all += 1.0)
        hits += std::any_of(map.beats.begin(), map.beats.end(), [&](const BeatMap::Beat &one) { return (!firsts || one.place == 0) && std::abs(one.second - true_[i]) <= within; });
    for (const BeatMap::Beat &one : map.beats)
        found += (!firsts || one.place == 0) && one.second > true_.front() - 0.1 && one.second < true_.back() + 0.1;
    return 200.0 * hits / (all + found);
}

double wander(double t) { return 1.0 + 0.04 * (0.6 * std::sin(t / 5.3) + 0.4 * std::sin(t / 1.9 + 1.0)); }

} // namespace

TEST(the_beats_and_bars_of_songs_with_a_clock_are_found)
{
    const auto steady = [](double tempo) { return [tempo](double) { return tempo; }; };
    const std::pair<const char *, Band> songs[] = {
        { "50 a minute", { .tempo = steady(50.0) } },
        { "99 a minute", { .tempo = steady(99.0) } },
        { "157 a minute", { .tempo = steady(157.0) } },
        { "174 a minute", { .tempo = steady(174.0) } },
        { "196 a minute", { .tempo = steady(196.0) } },
        { "220 a minute", { .tempo = steady(220.0) } },
        { "swing", { .tempo = steady(118.0), .swing = 0.66 } },
        { "in three", { .tempo = steady(104.0), .bar = 3 } },
        { "fast, in three", { .tempo = steady(168.0), .bar = 3 } },
        { "in six", { .tempo = steady(160.0), .bar = 3, .six = true } },
        { "the bass alone", { .tempo = steady(110.0), .drums = false, .chords = false } },
        { "noise", { .tempo = steady(122.0), .noise = 0.3 } },
        { "very quiet", { .tempo = steady(100.0), .level = 0.004 } },
    };
    for (const auto &[name, band] : songs) {
        const Song song = made(band);
        const BeatMap map = beatsOf(song.sound);
        note(std::string(name) + ": " + shown(right(song.beats, map, 0.01)) + " %, bars " + shown(right(song.beats, map, 0.07, true, size_t(band.bar))));
        CHECK(right(song.beats, map, 0.01) >= 99.0);
        CHECK_SAME(map.bar, band.chords ? band.bar : map.bar);
        CHECK(!band.chords || right(song.beats, map, 0.07, true, size_t(band.bar)) >= 95.0);
        CHECK(map.sure);
    }
}

TEST(a_quiet_part_gets_its_beats_from_where_the_drums_play)
{
    for (const Band &band : { Band { .tempo = [](double) { return 131.0; }, .bass = false, .from = 0.0, .to = 32.0 }, Band { .tempo = [](double) { return 126.0; }, .from = 20.0, .to = 40.0 } }) {
        const Song song = made(band);
        CHECK(right(song.beats, beatsOf(song.sound), 0.01) >= 99.0);
    }
}

TEST(the_bass_says_where_the_beat_is_when_the_snare_falls_between)
{
    const Song song = made({ .tempo = [](double) { return 125.0; }, .off = true });
    const BeatMap map = beatsOf(song.sound);
    note(shown(right(song.beats, map, 0.01)) + " %");
    CHECK(right(song.beats, map, 0.01) >= 99.0);
}

TEST(a_fast_song_is_sure_only_where_something_says_which_of_two_beats_counts)
{
    // The pulse takes every other beat. The kick says which, or the chords do; where every beat is struck alike nobody knows.
    enum What { Alike, Kick, Chords };
    const auto songOf = [](double tempo, What what) {
        Maker maker(48000, 60.0);
        const double step = 60.0 / tempo;
        size_t i = 0;
        for (double at = 0.31; at < 59.0; at += step, ++i) {
            if (what != Kick || i % 2 == 0)
                maker.kick(at);
            maker.hiss(at, what == Kick && i % 2 ? 0.5 : 0.1, what == Kick && i % 2 ? 0.04 : 0.012);
            for (const double height : { 261.6, 329.6, 392.0 })
                maker.note(at, 0.9 * step, height, what != Chords || i % 2 == 0 ? 0.06 : 0.012, 0.004, 0.2);
        }
        return maker.sound_of(1.0, 0.0004);
    };
    for (const double tempo : { 152.0, 172.0 }) {
        const BeatMap alike = beatsOf(songOf(tempo, Alike)), kick = beatsOf(songOf(tempo, Kick)), chords = beatsOf(songOf(tempo, Chords));
        note(shown(tempo, 0) + ": " + std::to_string(alike.pulse.size()) + ", " + std::to_string(kick.pulse.size()) + " and " + std::to_string(chords.pulse.size()) + " pulses");
        CHECK(!alike.beats.empty() && !alike.sure);
        CHECK(kick.sure && chords.sure);
    }
    CHECK(beatsOf(songOf(124.0, Alike)).sure); // there every beat has its pulse
}

TEST(kick_and_snare_by_turns_make_the_speed_certain)
{
    const auto speedOf = [](bool off) { return beatsOf(made({ .tempo = [](double) { return 141.0; }, .off = off }).sound).speed; };
    const double turns = speedOf(false);
    note(shown(turns, 3));
    CHECK(turns > 0.35);
}

TEST(a_fraction_of_an_onset_sample_cannot_double_a_clocks_pulse)
{
    const double span = 240.0, sample = 1.0 / Onsets::kPerSecond;
    for (const double boundary : { BeatMap::kCalmest, 2.0 * BeatMap::kCalmest }) {
        const double close = boundary * (1.0 - 0.75 * sample / span);
        CHECK(BeatMap::pulseTempo(close, span) == boundary);
        CHECK(BeatMap::pulseTempo(close, 2.0 * span) == close);
        CHECK(BeatMap::pulseTempo(close, 0.0) == close);
    }
}

TEST(the_pulse_is_the_same_whether_a_song_is_counted_slow_or_fast)
{
    // Tempo, beats in a bar, and so many pulses for each beat.
    for (const auto &[tempo, bar, many] : { std::tuple { 60.0, 4, 2.0 }, { 99.0, 4, 1.0 }, { 141.0, 4, 1.0 }, { 160.0, 4, 0.5 }, { 196.0, 4, 0.5 }, { 104.0, 3, 1.0 }, { 168.0, 3, 1.0 / 3.0 } }) {
        const double is = tempo;
        const Song song = made({ .tempo = [is](double) { return is; }, .bar = bar });
        const BeatMap map = beatsOf(song.sound);
        Numbers wanted;
        for (double beat = 0.0; beat < double(song.beats.size() - 1) + 1e-6; beat += 1.0 / many) {
            const size_t one = size_t(beat + 1e-6);
            wanted.push_back(song.beats[one] + (beat - double(one)) * 60.0 / tempo);
        }
        double hits = 0.0;
        for (const double at : wanted)
            hits += std::any_of(map.pulse.begin(), map.pulse.end(), [&](double one) { return std::abs(one - at) < 0.012; });
        note(shown(tempo, 0) + ": " + shown(100.0 * hits / double(wanted.size())) + " %, " + std::to_string(map.pulse.size()) + " of " + std::to_string(wanted.size()));
        CHECK(hits >= 0.97 * double(wanted.size()));
        CHECK(std::abs(double(map.pulse.size()) - double(wanted.size())) <= 4.0);
        CHECK(std::is_sorted(map.pulse.begin(), map.pulse.end()));
    }
}

TEST(a_song_may_change_its_tempo)
{
    const Song leaps = made({ .tempo = [](double t) { return t < 30.0 ? 100.0 : 140.0; } }), grows = made({ .tempo = [](double t) { return 90.0 + t / 2.0; } });
    const double one = right(leaps.beats, beatsOf(leaps.sound), 0.07), two = right(grows.beats, beatsOf(grows.sound), 0.07);
    note(shown(one) + " % where it leaps, " + shown(two) + " % where it grows");
    CHECK(one >= 97.0);
    CHECK(two >= 99.0);
}

TEST(a_player_who_leaves_the_tempo_is_followed)
{
    const Song band = made({ .tempo = [](double t) { return 88.0 * wander(t); }, .loose = 0.014 });
    const Song piano = made({ .tempo = [](double t) { return 76.0 * wander(t); }, .drums = false, .bass = false, .loose = 0.015 });
    const Song slows = made({ .tempo = [](double t) { return 100.0 * wander(t) * (1.0 - 0.12 * std::max(0.0, std::fmod(t, 19.2) / 19.2 - 0.85) / 0.15); }, .loose = 0.01 });
    const Song fast = made({ .tempo = [](double t) { return 168.0 * wander(t); }, .loose = 0.01 });
    for (const Song *const song : { &band, &piano, &slows, &fast }) {
        const double is = right(song->beats, beatsOf(song->sound), 0.07);
        note(shown(is) + " %");
        CHECK(is >= 97.0);
    }
}

TEST(what_has_no_beat_gets_none_or_says_that_it_is_not_sure)
{
    Random random(9);
    Numbers noise(48000 * 40);
    for (double &one : noise)
        one = 0.1 * (random.unit() - 0.5);
    CHECK(beatsOf(noise).beats.empty());
    CHECK(beatsOf(Numbers(48000 * 40, 0.0)).beats.empty());
    CHECK(beatsOf(tone(440.0, 48000, 48000 * 40)).beats.empty());
    Maker held(48000, 40.0);
    for (double at = 0.0; at < 40.0; at += 5.0 + 4.0 * held.random_.unit())
        held.note(at, 9.0, 130.8, 0.05, 1.5, 5.0);
    CHECK(!beatsOf(held.sound_of(1.0, 0.0004)).sure);
    for (int again = 0; again < 6; ++again) {
        Maker chance(48000, 60.0);
        chance.random_ = Random(uint64_t(again) + 20);
        for (double at = 0.0; at < 60.0; at -= 0.4 * std::log(chance.random_.unit() + 1e-9))
            chance.random_.unit() < 0.5 ? chance.kick(at) : chance.hiss(at, 0.5, 0.04);
        CHECK(!beatsOf(chance.sound_of(1.0, 0.0004)).sure);
    }
}

TEST(the_beats_are_the_same_however_the_song_is_cut_at_every_rate_and_wherever_it_begins)
{
    const Band band { .tempo = [](double) { return 113.0; } };
    const Song song = made(band, 30.0);
    const BeatMap map = beatsOf(song.sound);
    const auto same = [&](const BeatMap &other, double later, double within) {
        CHECK_SAME(other.beats.size(), map.beats.size());
        for (size_t i = 0; i < std::min(map.beats.size(), other.beats.size()); ++i)
            CHECK(std::abs(other.beats[i].second - map.beats[i].second - later) <= within && other.beats[i].place == map.beats[i].place);
    };
    same(beatsOf(song.sound, 48000, 7), 0.0, 0.0);
    for (const uint32_t rate : { 22050u, 32000u, 44100u, 96000u, 192000u }) {
        const Song other = made(band, 30.0, rate);
        CHECK(right(other.beats, beatsOf(other.sound, rate), 0.01) >= 99.0);
    }
    // A hundred times as quiet it is the same song.
    Numbers quiet = song.sound;
    for (double &one : quiet)
        one *= 0.01;
    const BeatMap soft = beatsOf(quiet);
    same(soft, 0.0, 0.002);
    for (size_t i = 0; i < std::min(soft.beats.size(), map.beats.size()); ++i)
        CHECK(std::abs(soft.beats[i].clear / map.beats[i].clear - 1.0) < 0.05);
    // Four seconds of nothing before it. There the beats go on, as they do before any song.
    const BeatMap later = beatsOf(song.sound, 48000, 1, 4.0);
    Numbers beats = song.beats;
    for (double &one : beats)
        one += 4.0;
    CHECK(right(beats, later, 0.01) >= 99.0);
}

TEST(no_beat_lies_outside_the_song_wherever_it_is_cut)
{
    // Played by hand, and it begins and ends a little beside a beat, whose sound is still heard or not yet.
    const Song songs[] = { made({ .tempo = [](double t) { return 88.0 * wander(t); }, .loose = 0.03 }, 30.0), made({ .tempo = [](double t) { return 96.0 * wander(t); }, .drums = false, .bass = false, .loose = 0.03 }, 30.0) };
    int outside = 0, songsWith = 0;
    for (const Song &song : songs)
        for (int i = -10; i <= 10; ++i) {
            const auto at = [&](double beat) { return ptrdiff_t((beat + 0.006 * i) * 48000); };
            const Numbers part(song.sound.begin() + at(song.beats[2]), song.sound.begin() + at(song.beats[song.beats.size() - 3]));
            const BeatMap map = beatsOf(part);
            songsWith += map.beats.size() > 20;
            for (const BeatMap::Beat &one : map.beats)
                outside += one.second < 0.0 || one.second > double(part.size()) / 48000.0 + 0.004;
        }
    note(std::to_string(outside) + " outside, " + std::to_string(songsWith) + " songs with beats");
    CHECK_SAME(songsWith, 42);
    CHECK_SAME(outside, 0);
}

TEST(a_song_in_two_parts_and_two_rates_has_one_way_of_beats)
{
    const Band band { .tempo = [](double) { return 120.0; } };
    const Song first = made(band, 24.31, 44100), second = made(band, 24.0, 48000);
    OnsetFinder finder;
    finder.begin(of(44100, 1), 0.0);
    finder.feed(first.sound.data(), int64_t(first.sound.size()));
    finder.begin(of(48000, 1), 24.5); // its first beat is a whole number of beats behind the first part's
    finder.feed(second.sound.data(), int64_t(second.sound.size()));
    const Onsets all = finder.finish();
    CHECK_SAME(all.jumps[0].size(), size_t(48.5 * Onsets::kPerSecond));
    CHECK(all.jumps[1].size() == all.jumps[0].size() && all.bass.size() == all.chords.size());
    Numbers beats = first.beats;
    for (const double one : second.beats)
        beats.push_back(one + 24.5);
    CHECK(right(beats, findBeats(all, kNoStop), 0.02) >= 97.0);
}

TEST(measuring_a_song_finds_its_beats_and_ends_when_it_is_told_to)
{
    const Song song = made({ .tempo = [](double) { return 128.0; } }, 20.0);
    std::vector<float> both;
    for (const double is : song.sound)
        both.push_back(float(is)), both.push_back(float(is));
    const Bytes file = floatWav(48000, 2, both);
    MemoryReader reader(file);
    const auto found = measure(reader, 10, kNoStop);
    CHECK(found.has_value());
    CHECK(right(song.beats, found->beats, 0.01) >= 99.0);
    CHECK_SAME(kMeasuredBy > 5, true); // what was kept before that has none

    const Onsets all = heard(song.sound);
    std::atomic<bool> stop { true };
    CHECK(findBeats(all, stop).beats.empty());
    // An hour and more has none, and costs no memory.
    OnsetFinder finder;
    finder.begin(of(8000, 1), 3590.0);
    const Numbers silence(8000 * 20, 0.0);
    finder.feed(silence.data(), int64_t(silence.size()));
    CHECK(finder.finish().jumps[0].empty());
}

namespace {

// What plays on beats that are given one by one, so that a part of a song can begin where nobody expects it. Two styles: the
// drums alone, or a whole band.
struct Parts {
    explicit Parts(double seconds, bool band_, double hat_ = 0.5) : maker(48000, seconds), band(band_), hat(hat_) { }
    enum What { All, Drums, Rest }; // the rest: bass and hats

    void play(const Numbers &at, size_t first, double step, What what = All, double level = 1.0, double later = 0.0)
    {
        constexpr std::array<int, 4> kRoots { 0, 9, 5, 7 };
        for (size_t i = 0; i < at.size(); ++i) {
            const double second = at[i] + later * step;
            const size_t beat = first + i;
            if (what != Rest) {
                if (beat % 2 == 0)
                    maker.put(second, 0.2, [&](double t) { return level * 0.5 * std::sin(kTurn * 64.0 * t) * std::exp(-t / 0.065); });
                else
                    maker.hiss(second, level, 0.041);
            }
            if (what != Drums)
                maker.hiss(second + step * hat, 0.08, 0.02);
            if (band && what != Drums) {
                maker.hiss(second, 0.1, 0.012);
                maker.note(second, 0.8 * step, 65.4 * std::exp2((kRoots[beat / 4 % 4] + (beat % 2 ? 7 : 0)) % 12 / 12.0), 0.15, 0.006, 0.3);
            }
        }
    }
    BeatMap map() { return beatsOf(maker.sound_of(1.0, 0.0004)); }

    Maker maker;
    const bool band;
    const double hat; // where between two beats it falls
};

Numbers evenly(double from, size_t count, double step)
{
    Numbers all;
    for (size_t i = 0; i < count; ++i)
        all.push_back(from + double(i) * step);
    return all;
}
Numbers part(const Numbers &all, size_t from, size_t to) { return { all.begin() + ptrdiff_t(from), all.begin() + ptrdiff_t(to) }; }

// What the map tells from the first of these beats to the last one.
struct Told {
    int met = 0;    // of the beats, by the pulse
    int beside = 0; // pulses that lie on none of them
    int clear = 0;  // beats of the map that are sure
};
Told told(const BeatMap &map, const Numbers &beats)
{
    const auto meets = [](const Numbers &all, double at) { return std::any_of(all.begin(), all.end(), [at](double one) { return std::abs(one - at) < 0.04; }); };
    const auto within = [&](double at) { return at > beats.front() - 0.05 && at < beats.back() + 0.05; };
    Told is;
    for (const double at : beats)
        is.met += meets(map.pulse, at);
    for (const double at : map.pulse)
        is.beside += within(at) && !meets(beats, at);
    for (const BeatMap::Beat &one : map.beats)
        is.clear += within(one.second) && one.clear >= BeatMap::kClear;
    return is;
}
std::string shown(const Told &is) { return std::to_string(is.met) + " met, " + std::to_string(is.beside) + " beside, " + std::to_string(is.clear) + " clear"; }

// Forty of 160 beats, whose music lies aside by a part of a beat; `quiet` is how much of the drums is left where it was.
struct Moved {
    Told before, there, behind;
    bool sure = false;
};
Moved aside(bool band, double tempo, double by, double quiet, bool drumsOnly = false)
{
    const double step = 60.0 / tempo;
    const Numbers all = evenly(0.5, 160, step), middle = part(all, 60, 100);
    Parts song(all.back() + 1.5, band);
    song.play(part(all, 0, 60), 0, step), song.play(part(all, 100, 160), 100, step);
    song.play(middle, 60, step, drumsOnly ? Parts::Drums : Parts::All, 1.0, by);
    if (drumsOnly)
        song.play(middle, 60, step, Parts::Rest);
    if (quiet > 0.0)
        song.play(middle, 60, step, Parts::Drums, quiet);
    const BeatMap map = song.map();
    const Moved is { told(map, part(all, 0, 58)), told(map, part(all, 62, 98)), told(map, part(all, 102, 160)), map.sure };
    note(test::shown(tempo, 0) + ", " + test::shown(by, 2) + " aside over " + test::shown(quiet, 2) + ": " + shown(is.there) + "; before " + shown(is.before) + "; behind " + shown(is.behind));
    return is;
}

} // namespace

TEST(no_beat_is_told_where_the_rhythm_lies_aside_and_nothing_is_left_of_it)
{
    // The song comes back to its clock, so nobody can say whether its beat had moved.
    for (const bool band : { false, true })
        for (const double tempo : { 96.0, 120.0, 136.0 })
            for (const double by : { 0.25, 0.5 })
                for (const double quiet : { 0.0, 0.12 }) {
                    const Moved is = aside(band, tempo, by, quiet);
                    CHECK(is.sure);
                    CHECK(is.there.met == 0 && is.there.beside == 0 && is.there.clear == 0);
                    CHECK(is.before.met >= 56 && is.behind.met >= 56 && is.before.beside + is.behind.beside == 0);
                }
    // Between the divisions of the beat too, where the finder does not go along with it by itself.
    for (const double quiet : { 0.0, 0.12 }) {
        const Moved is = aside(false, 96.0, 0.4, quiet);
        CHECK(is.there.met == 0 && is.there.beside == 0 && is.there.clear == 0);
        CHECK(is.before.met >= 56 && is.behind.met >= 56);
    }
}

TEST(a_beat_that_is_still_heard_goes_on_under_a_louder_rhythm)
{
    // It is told by its clock, and not called clear: what is beside it is louder.
    for (const double tempo : { 96.0, 120.0, 136.0 })
        for (const double by : { 0.25, 0.5 })
            for (const bool drumsOnly : { false, true }) {
                const Moved is = aside(drumsOnly, tempo, by, drumsOnly ? 0.0 : 0.5, drumsOnly);
                CHECK(is.there.met >= 34 && is.there.beside == 0);
                CHECK(is.there.clear == 0);
                CHECK(is.before.clear >= 54 && is.behind.clear >= 54);
            }
}

namespace {

// 160 beats at 120 a minute, and from one of them on all lies so much of a beat later. First what is told of the shorter part.
struct Cut {
    Told shorter, longer;
    bool sure = false;
};
Cut cut(bool band, size_t at, double by, double hat)
{
    const double step = 0.5;
    const Numbers first = evenly(0.5, at, step), second = evenly(0.5 + (double(at) + by) * step, 160 - at, step);
    Parts song(82.0, band, hat);
    song.play(first, 0, step), song.play(second, at, step);
    const BeatMap map = song.map();
    const Told one = told(map, first), two = told(map, second);
    note(test::shown(by, 2) + " later from beat " + std::to_string(at) + " on: " + shown(one) + "; " + shown(two));
    return at < 80 ? Cut { one, two, map.sure } : Cut { two, one, map.sure };
}

} // namespace

TEST(behind_an_edit_the_beats_are_where_the_song_goes_on)
{
    for (const bool band : { false, true })
        for (const size_t at : { size_t(60), size_t(100) })
            for (const double by : { 0.15, 0.4, 0.6, 0.85 }) {
                const Cut is = cut(band, at, by, 0.5);
                CHECK(is.sure);
                CHECK(is.shorter.met >= 57 && is.longer.met >= 96 && is.shorter.beside + is.longer.beside <= 3);
            }
    // A third is no division of a beat that is played in halves or quarters.
    for (const double hat : { 0.25, 0.5 })
        for (const double by : { 1.0 / 3.0, 2.0 / 3.0 })
            CHECK(cut(false, 100, by, hat).shorter.met >= 57);
}

TEST(a_first_or_last_part_on_a_division_of_the_beat_is_silent)
{
    // It may have been cut there. But so an introduction sounds that is played beside the beat, before the band comes in on it.
    const auto isSilent = [](const Cut &is) { return is.sure && is.shorter.met + is.shorter.beside <= 2 && is.longer.met >= 97 && is.longer.beside == 0; };
    for (const bool band : { false, true })
        for (const size_t at : { size_t(60), size_t(100) })
            for (const double by : { 0.25, 0.5, 0.75 })
                CHECK(isSilent(cut(band, at, by, 0.5)));
    for (const double by : { 1.0 / 3.0, 2.0 / 3.0 }) // where the song swings
        CHECK(isSilent(cut(false, 100, by, 2.0 / 3.0)));
}

TEST(a_silence_is_bridged_only_by_a_clock_that_comes_back)
{
    const double step = 0.5;
    const Numbers all = evenly(0.5, 160, step), silence = part(all, 64, 96);
    const auto songOf = [&](const Numbers &from, const Numbers &to, double length) {
        Parts song(to.back() + 1.5, true);
        song.play(from, 0, length), song.play(to, 100, length);
        return song.map();
    };
    const BeatMap back = songOf(part(all, 0, 60), part(all, 100, 160), step);
    note("the same clock: " + shown(told(back, silence)));
    CHECK(told(back, silence).met == 32 && told(back, silence).clear == 0);
    for (const double by : { 0.25, 0.5 }) {
        Numbers later = part(all, 100, 160);
        for (double &one : later)
            one += by * step;
        const BeatMap map = songOf(part(all, 0, 60), later, step);
        note(test::shown(by, 2) + " later: " + shown(told(map, silence)) + "; then " + shown(told(map, later)));
        CHECK(told(map, silence).met + told(map, silence).beside == 0);
        CHECK(told(map, later).met >= 57);
    }
    // A player whom nobody hears can be anywhere.
    Numbers hand { 0.5 };
    for (size_t i = 0; i < 159; ++i)
        hand.push_back(hand.back() + step / wander(hand.back()));
    const BeatMap map = songOf(part(hand, 0, 60), part(hand, 100, 160), step);
    note("by hand: " + shown(told(map, part(hand, 64, 96))) + "; before " + shown(told(map, part(hand, 0, 58))));
    CHECK(told(map, part(hand, 64, 96)).met + told(map, part(hand, 64, 96)).beside == 0);
    CHECK(told(map, part(hand, 0, 58)).met >= 52);
}

TEST(a_song_that_stops_and_begins_anew_has_no_pulse_in_between)
{
    for (const double pause : { 3.3, 8.6 }) {
        const double step = 0.5;
        const Numbers first = evenly(0.5, 80, step), second = evenly(0.5 + (80.0 + pause) * step, 80, step);
        Parts song(second.back() + 1.5, true);
        song.play(first, 0, step), song.play(second, 80, step);
        const BeatMap map = song.map();
        const auto between = std::count_if(map.pulse.begin(), map.pulse.end(), [&](double at) { return at > first.back() + 0.1 && at < second.front() - 0.1; });
        note(test::shown(pause) + " beats: " + std::to_string(between) + " pulses; " + shown(told(map, first)) + "; " + shown(told(map, second)));
        CHECK(between <= 1);
        CHECK(told(map, first).met >= 77 && told(map, second).met >= 77);
    }
}

TEST(what_plays_alone_before_the_band_is_no_edit)
{
    // Between the beats, as it goes on when the band is there; and in even eighths, which say nothing against the clock.
    for (const bool eighths : { false, true }) {
        const double step = 60.0 / 96.0;
        const Numbers all = evenly(0.5, 160, step), before = part(all, 0, 40);
        Parts song(all.back() + 1.5, true);
        song.play(part(all, 40, 160), 40, step);
        for (const double at : eighths ? before : all)
            for (const double later : { 0.0, 0.5 })
                if (eighths || later > 0.0)
                    song.maker.note(at + later * step, 0.3 * step, 523.0, 0.1, 0.004, 0.15);
        const BeatMap map = song.map();
        note((eighths ? "eighths: " : "between: ") + shown(told(map, before)) + "; then " + shown(told(map, part(all, 42, 160))));
        CHECK(told(map, before).beside == 0 && (!eighths || told(map, before).met >= 36));
        CHECK(told(map, part(all, 42, 160)).met >= 114);
    }
}

TEST(a_part_in_another_tempo_has_a_pulse_of_its_own)
{
    const double slow = 0.5, fast = 0.5 / 1.3;
    const Numbers first = evenly(0.5, 80, slow), second = evenly(0.5 + 80.0 * slow, 100, fast);
    Parts song(second.back() + 1.5, true);
    song.play(first, 0, slow), song.play(second, 80, fast);
    const BeatMap map = song.map();
    note("120 a minute: " + shown(told(map, first)) + "; 156: " + shown(told(map, second)));
    CHECK(told(map, first).met >= 77 && told(map, first).beside <= 1);
    CHECK(told(map, second).met >= 47 && told(map, second).met <= 52);
}

TEST(the_work_behind_stands_back_and_the_caller_does_not)
{
#ifdef _WIN32
    const auto now = [] { return GetThreadPriority(GetCurrentThread()); };
    const int back = THREAD_PRIORITY_LOWEST;
#else
    const auto now = [] {
        int policy = -1;
        sched_param how {};
        pthread_getschedparam(pthread_self(), &policy, &how);
        return policy;
    };
    const int back = SCHED_IDLE;
#endif
    const int before = now();
    int within = -1;
    CHECK(behind([&] { within = now(); }));
    CHECK_SAME(within, back);
    CHECK_SAME(now(), before);
    // What goes wrong there is told here.
    std::string said;
    try {
        behind([] { throw std::runtime_error("no"); });
    } catch (const std::runtime_error &error) {
        said = error.what();
    }
    CHECK_SAME(said, std::string("no"));
}

TEST(work_that_may_not_stand_back_is_done_and_says_so_and_without_a_thread_it_is_not_done)
{
    bool isDone = false;
    const auto work = [&] { isDone = true; };
    CHECK(!behind(work, Aside { kAside.begin, [] { return false; } }));
    CHECK(isDone);
    isDone = false;
    std::string said;
    try {
        behind(work, Aside { [](std::function<void()>) -> std::thread { throw std::system_error(std::make_error_code(std::errc::resource_unavailable_try_again)); },
                             kAside.standBack });
    } catch (const std::runtime_error &error) {
        said = error.what();
    }
    CHECK(!isDone); // never by the caller, before all others
    CHECK(said.find("thread") != std::string::npos);
}
