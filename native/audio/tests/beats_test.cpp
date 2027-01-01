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
