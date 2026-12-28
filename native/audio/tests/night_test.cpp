// Night Mode: the whole song is planned before it is heard. Each of its sections has one level, and only between two of them
// does it move, slowly. The same place always has the same gain, nothing jumps, and off it is not there at all.
#include <functional>

#include "../src/engine/finish.h"
#include "../src/measure.h"
#include "../src/sound/night.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000;
constexpr double kWhole = -24.0; // LUFS, nearly: what a song below has where its level is 0 dB

Format of(uint32_t rate, uint32_t channels) { return { rate, channels, usualLayout(channels), SampleType::F32, 32, false }; }

// How loud a song is at a time in seconds, in dB.
using Course = std::function<double(double)>;

// The levels one after the other, so many seconds each.
Course steps(std::vector<double> levels, double each)
{
    return [levels = std::move(levels), each](double t) { return levels[std::min(size_t(t / each), levels.size() - 1)]; };
}

// Two notes, a bass, a beat and a little noise, another sound on every channel. The same place always sounds the same.
Numbers made(uint32_t rate, uint32_t channels, double seconds, const Course &course, double from = 0.0)
{
    Random random(9);
    Numbers all;
    for (auto i = int64_t(from * rate); i < int64_t((from + seconds) * rate); ++i) {
        const double t = double(i) / rate, loud = 0.05 * std::pow(10.0, course(t) / 20.0);
        const double beat = 0.7 + 0.8 * std::exp(-9.0 * std::fmod(t, 0.5));
        for (uint32_t c = 0; c < channels; ++c)
            all.push_back(loud * beat * (std::sin(kTurn * 220.0 * t + c) + std::sin(kTurn * (331.0 + 40.0 * c) * t) + 0.8 * std::sin(kTurn * 70.0 * t)
                                         + 0.2 * (2.0 * random.unit() - 1.0)));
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

using Line = std::vector<uint8_t>;

Line lineOf(const Bytes &song)
{
    MemoryReader reader(song);
    const auto found = measure(reader, 10, kNoStop);
    CHECK(found.has_value());
    return found->line;
}

// A line without a song: how loud, for how many seconds, and how high it goes.
struct Stretch {
    double loudness = 0.0, seconds = 0.0, peak = -30.0;
};
Line lineOf(const std::vector<Stretch> &stretches)
{
    const auto number = [](double decibels_) { return uint8_t(std::clamp(std::round((decibels_ + 70.0) / 0.3), 0.0, 255.0)); };
    Line line;
    for (const Stretch &one : stretches)
        for (int i = 0; i < int(one.seconds * 2.0); ++i)
            line.push_back(number(one.loudness)), line.push_back(number(one.peak));
    return line;
}

using Planned = std::shared_ptr<const NightPlan>;

Planned planOf(Line line, const NightSong::Wish &wish = {})
{
    NightSong song;
    song.learn(std::move(line));
    return song.plan(wish);
}

// The levels of a plan that hold for a while, each with the seconds from which and up to which it does.
struct Held {
    double from = 0.0, until = 0.0, gain = 0.0;
};
std::vector<Held> heldBy(const NightPlan &plan, double seconds)
{
    std::vector<Held> all;
    for (int64_t i = 0; double(i) / 100.0 < seconds; ++i) {
        const double at = double(i) / 100.0, gain = plan.at(at).gain;
        if (!all.empty() && all.back().gain == gain)
            all.back().until = at;
        else if (plan.at(at + 0.05).gain == gain)
            all.push_back({ at, at, gain });
    }
    return all;
}

std::string told(const std::vector<Held> &all)
{
    std::string text;
    for (const Held &one : all)
        text += (text.empty() ? "" : ", ") + shown(one.gain) + " dB from " + shown(one.from) + " to " + shown(one.until);
    return text;
}

// Songs behind one another in their own rate, as the mixer has them, but without its fades.
struct Row {
    Bell mixer, control;
    std::vector<Cue> cues;

    explicit Row(const std::vector<Bytes> &songs)
    {
        for (const Bytes &song : songs) {
            const auto deck = std::make_shared<Deck>(std::make_shared<Song>(cues.size() + 1, Player::reading(song)), 0, mixer, control);
            while (!deck->ready())
                std::this_thread::yield();
            cues.push_back({ deck, nullptr, SpeakerMap(deck->format(), deck->format()), 1.0, {} });
        }
    }
    Format format() const { return of(cues[0].deck->format().rate, cues[0].deck->format().channels); }
    // The same row at night.
    std::vector<Cue> night(const std::vector<Bytes> &songs) const
    {
        std::vector<Cue> all = cues;
        for (size_t i = 0; i < all.size(); ++i)
            all[i].night = planOf(lineOf(songs[i]));
        return all;
    }
};

struct Mixed {
    Numbers sound;
    std::vector<float> seen;
    std::vector<uint8_t> depths;
    int64_t limited = 0;
};

// The next frames, in pieces of any size.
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
        all.limited += piece.limited;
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

// What came out against what went in, in dB, for every hundredth of a second.
Numbers gains(const Numbers &in, const Numbers &out, uint32_t rate, uint32_t channels)
{
    const size_t piece = rate / 100 * channels;
    Numbers all;
    for (size_t at = 0; at + piece <= std::min(in.size(), out.size()); at += piece) {
        double before = 1e-30, behind = 1e-30;
        for (size_t i = at; i < at + piece; ++i)
            before += in[i] * in[i], behind += out[i] * out[i];
        all.push_back(10.0 * std::log10(behind / before));
    }
    return all;
}

// The loudness of the last `seconds`, for every tenth of one, in LUFS.
Numbers loudness(const Numbers &sound, uint32_t rate, uint32_t channels, double seconds)
{
    const Weighing ear(of(rate, channels));
    const int64_t tenth = rate / 10;
    Numbers memory(ear.remembers(), 0.0), powers, all;
    for (int64_t at = 0; (at + tenth) * channels <= int64_t(sound.size()); at += tenth) {
        Numbers squares(ear.squares(), 0.0);
        ear.pass(memory.data(), squares.data(), sound.data() + at * channels, tenth);
        powers.push_back(ear.power(squares.data(), tenth));
    }
    const auto length = size_t(seconds * 10.0);
    for (size_t i = length; i <= powers.size(); ++i) {
        double sum = 1e-15;
        for (size_t k = i - length; k < i; ++k)
            sum += powers[k] / double(length);
        all.push_back(Weighing::toLoudness(sum));
    }
    return all;
}

// The loudness range of EBU Tech 3342: of the last three seconds each, without the quietest ones, from the tenth to the 95th
// of a hundred.
double range(const Numbers &sound, uint32_t rate, uint32_t channels)
{
    Numbers all = loudness(sound, rate, channels, 3.0);
    std::erase_if(all, [](double is) { return is < -70.0; });
    double sum = 0.0;
    for (const double is : all)
        sum += Weighing::toPower(is) / double(all.size());
    std::erase_if(all, [least = Weighing::toLoudness(sum) - 20.0](double is) { return is < least; });
    std::sort(all.begin(), all.end());
    return all[size_t(std::lround(0.95 * double(all.size() - 1)))] - all[size_t(std::lround(0.10 * double(all.size() - 1)))];
}

} // namespace

TEST(night_mode_gives_every_section_of_a_song_one_level)
{
    const std::vector<Stretch> song { { -30, 40 }, { -16, 60 }, { -24, 30 }, { -12, 50 }, { -36, 20 }, { -18, 40 } };
    const Line line = lineOf(song);
    double sum = 0.0, all = 0.0;
    for (const Stretch &one : song)
        if (one.loudness > -30.0) // the quietest do not count for the whole
            sum += Weighing::toPower(one.loudness) * one.seconds, all += one.seconds;
    const double whole = Weighing::toLoudness(sum / all);
    const Planned plan = planOf(line);
    const std::vector<Held> held = heldBy(*plan, all + 60.0);
    note(told(held));
    CHECK_SAME(held.size(), song.size());
    double begins = 0.0;
    for (size_t i = 0; i < song.size(); ++i) {
        const Case at("section " + std::to_string(i));
        const double ends = begins + song[i].seconds;
        CHECK(std::abs(held[i].gain - (whole - song[i].loudness) / 2.0) < 0.3);
        // The way over lies in the quieter one: it is over as the loud one begins, and begins as that ends.
        const double before = i > 0 ? held[i - 1].gain : held[i].gain, behind = i + 1 < song.size() ? held[i + 1].gain : held[i].gain;
        CHECK(std::abs(held[i].from - begins - std::max(held[i].gain - before, 0.0) / 3.0) < 0.03);
        CHECK(std::abs(ends - held[i].until - std::max(held[i].gain - behind, 0.0) / 3.0) < 0.03);
        begins = ends;
    }
    for (double at = 0.0; at < begins; at += 0.01)
        CHECK(std::abs(plan->at(at + 0.01).gain - plan->at(at).gain) < 3.0 * 0.01 + 1e-9);
    // Of an album whose songs are to stay as unlike as they are, all of it lies so much lower or higher.
    const Planned soft = planOf(line, { .album = whole + 6.0 });
    for (const Held &one : held)
        CHECK(std::abs(soft->at(one.from + 0.1).gain - std::min(one.gain + 3.0, 12.0)) < 1.0);
    CHECK(soft->at(1e6).gain == soft->at(begins).gain && plan->at(1e6).gain == plan->at(begins).gain);
}

TEST(what_is_shorter_than_a_section_and_what_nobody_would_tell_apart_moves_nothing)
{
    const auto levels = [](const std::vector<Stretch> &parts, int times) {
        std::vector<Stretch> song;
        for (int i = 0; i < times; ++i)
            song.insert(song.end(), parts.begin(), parts.end());
        return heldBy(*planOf(lineOf(song)), 1000.0).size();
    };
    CHECK_SAME(levels({ { -14, 0.5 }, { -26, 0.5 } }, 120), size_t(1)); // a slow beat
    CHECK_SAME(levels({ { -14, 3 }, { -22, 2 } }, 30), size_t(1));       // phrases
    CHECK_SAME(levels({ { -14, 10 }, { -17.2, 10 } }, 6), size_t(1));   // lines that are a little louder than others
    CHECK_SAME(levels({ { -14, 40 }, { -16.4, 40 } }, 6), size_t(1));   // a refrain that is hardly louder
    CHECK_SAME(levels({ { -14, 20 }, { -20, 20 } }, 6), size_t(12));    // and one that is
    // Every section is eight seconds long at least, whatever the song is like.
    Random random(8);
    size_t sections = 0;
    for (int i = 0; i < 40; ++i) {
        std::vector<Stretch> song;
        for (int64_t k = 5 + random.below(60); k > 0; --k)
            song.push_back({ -10.0 - 20.0 * random.unit(), 0.5 * double(1 + random.below(50)) });
        const Planned plan = planOf(lineOf(song));
        double seconds = 0.0, last = -1e9;
        for (const Stretch &one : song)
            seconds += one.seconds;
        const std::vector<Held> held = heldBy(*plan, seconds);
        for (size_t k = 1; k < held.size(); ++k) {
            const double cut = held[k].gain > held[k - 1].gain ? held[k - 1].until : held[k].from;
            const double comes = std::max(held[k].gain - held[k - 1].gain, 0.0) / 3.0;
            const double goes = k + 1 < held.size() ? std::max(held[k].gain - held[k + 1].gain, 0.0) / 3.0 : 0.0;
            CHECK(held[k].until - held[k].from > comes + goes - 0.1);
            CHECK(cut - last > 7.9 && std::abs(held[k].gain - held[k - 1].gain) >= 1.5);
            last = cut;
        }
        for (double at = 0.0; at < seconds; at += 0.05)
            CHECK(std::abs(plan->at(at + 0.05).gain - plan->at(at).gain) < 3.0 * 0.05 + 1e-9);
        sections += held.size();
    }
    note(std::to_string(sections) + " sections in 40 songs made by chance");
}

TEST(a_place_that_would_move_for_longer_than_it_holds_its_level_gets_none_of_its_own)
{
    const auto held = [](const std::vector<Stretch> &song) {
        double seconds = 0.0;
        for (const Stretch &one : song)
            seconds += one.seconds;
        return heldBy(*planOf(lineOf(song)), seconds);
    };
    // 20 dB quieter: 3.3 s up and as long down again. In ten seconds that is a slide, in twenty it is a level.
    CHECK_SAME(held({ { -14, 60 }, { -34, 10 }, { -14, 60 } }).size(), size_t(1));
    CHECK_SAME(held({ { -14, 60 }, { -34, 20 }, { -14, 60 } }).size(), size_t(3));
    // It goes to the neighbour whose level is nearer, whichever that is.
    const std::vector<Stretch> falls { { -14, 60 }, { -40, 8 }, { -28, 24 }, { -14, 60 } }, rises { falls.rbegin(), falls.rend() };
    for (const auto &song : { falls, rises }) {
        const std::vector<Held> is = held(song);
        note(told(is));
        CHECK(is.size() == 3 && is[1].gain > 6.0 && is[1].gain < 9.0 && is[1].until - is[1].from > 24.0);
    }
    // Beside silence its ways lie in that, and it holds its level from its beginning to its end.
    const Stretch loud { -14, 60 }, silent { -80, 8 }, quiet { -34, 10 };
    for (const std::vector<Stretch> &song : { std::vector { loud, silent, quiet, silent, loud }, std::vector { loud, silent, quiet, loud } }) {
        const std::vector<Held> is = held(song);
        CHECK(is.size() == 3 && std::abs(is[1].gain - 10.0) < 0.3 && is[1].from < 68.02 && is[1].until > (song.size() == 5 ? 77.98 : 74.0));
    }
}

TEST(a_quiet_section_is_lifted_until_its_highest_value_would_reach_the_limiter)
{
    // The quiet one asks for 10 dB, and one beat in it goes up to -7 dB.
    const std::vector<Stretch> song { { -14, 60 }, { -34, 20, -20 }, { -34, 0.5, -7 }, { -34, 20, -20 }, { -14, 30 } };
    const auto lift = [&](double raised) { return planOf(lineOf(song), { .raised = raised })->at(80.0).gain; };
    CHECK(std::abs(lift(-10.0) - 10.0) < 0.3);
    CHECK(std::abs(lift(0.0) - 6.0) < 0.31 && lift(0.0) <= 6.0); // 1 dB below full scale
    CHECK(std::abs(lift(4.0) - 2.0) < 0.31 && lift(4.0) <= 2.0);
    CHECK_SAME(lift(20.0), 0.0);
    // In the player: a soft song that is made as loud as the others, with one sharp beat in its quiet section.
    Numbers sound = made(48000, 2, 60.0, steps({ -4, -24, -4 }, 20.0));
    sound[size_t(30 * kSecond) * 2] = 0.2;
    const Bytes file = wav(48000, 2, sound);
    MemoryReader reader(file);
    const Measurement is = *measure(reader, 10, kNoStop);
    Player player(of(48000, 2));
    Wishes wish;
    wish.leveling = Leveling::Track;
    wish.night = true;
    player.sound(wish);
    player.track(file, 1, 0, measuredAs(*is.loudness, is.peak), is.line);
    player.send(Kind::Play);
    const Numbers got = numbers(player.run(58 * kSecond), SampleType::F32);
    const double before = -18.0 - *is.loudness, highest = decibels(got[size_t(30 * kSecond) * 2]);
    note("a beat that is " + shown(before) + " dB louder than in the file goes to " + shown(highest) + " dB at night, not to " + shown(decibels(0.2) + before + 10.0));
    CHECK(before > 5.0 && highest <= -1.0 && highest > -2.0);
    CHECK_SAME(player.state().limited, uint64_t(0));
    player.clean();
}

TEST(silence_is_not_lifted_and_a_song_dies_away_as_it_was_mixed)
{
    // What is nearly silent is lifted less, and what is silent not at all.
    const auto lift = [](double quieter) { return planOf(lineOf({ { -14, 60 }, { -14 - quieter, 30, -60 }, { -14, 60 } }))->at(75.0).gain; };
    std::string text;
    for (const auto &[quieter, wanted] : { std::pair { 10.0, 5.0 }, { 20.0, 10.0 }, { 28.0, 12.0 }, { 36.0, 6.0 }, { 45.0, 0.0 } }) {
        const Case at(shown(quieter) + " dB quieter");
        CHECK(std::abs(lift(quieter) - wanted) < 0.5);
        text += (text.empty() ? "" : ", ") + shown(quieter, 0) + " by " + shown(lift(quieter));
    }
    note("so many dB quieter, lifted by so many: " + text);
    // Silence between two quiet parts: the lift goes and comes back inside it, where nobody hears it move.
    const Planned paused = planOf(lineOf({ { -14, 60 }, { -30, 30 }, { -80, 10 }, { -30, 30 }, { -14, 60 } }));
    CHECK(paused->at(89.9).gain == paused->at(70.0).gain && paused->at(100.1).gain == paused->at(70.0).gain && paused->at(95.0).gain == 0.0);
    // A song that fades out does not get louder on its way, but one with a quiet end does.
    std::vector<Stretch> fades { { -24, 30 }, { -12, 60 } }, soft = fades;
    for (int i = 0; i < 24; ++i)
        fades.push_back({ -12.0 - 2.5 * i, 0.5 });
    soft.push_back({ -26, 20 });
    CHECK(planOf(lineOf(fades))->at(1e6).gain < 0.0 && planOf(lineOf(soft))->at(1e6).gain > 4.0);
    CHECK_SAME(heldBy(*planOf(lineOf(fades)), 110.0).size(), size_t(2));
}

TEST(a_mix_of_ten_hours_is_planned_in_a_moment)
{
    Random random(3);
    std::vector<Stretch> mix, still { { -14, 36000 } };
    for (double seconds = 0.0; seconds < 36000.0; seconds += mix.back().seconds)
        mix.push_back({ -10.0 - 20.0 * random.unit(), 0.5 * double(1 + random.below(80)) });
    for (const auto &song : { mix, still }) {
        const Line line = lineOf(song);
        const auto begins = std::chrono::steady_clock::now();
        const Planned plan = planOf(line);
        const double took = std::chrono::duration<double>(std::chrono::steady_clock::now() - begins).count();
        note("ten hours take " + shown(1000.0 * took, 0) + " ms, " + std::to_string(line.size()) + " bytes, " + std::to_string(heldBy(*plan, 36000.0).size()) + " sections");
        CHECK(took < 2.0);
    }
}

TEST(night_mode_halves_how_unlike_the_places_of_a_song_are)
{
    const std::vector<double> levels { 0, -14, -6, 4, -10, 6, -20, 0 };
    const Numbers song = made(48000, 2, 20.0 * double(levels.size()), steps(levels, 20.0));
    const std::vector<Bytes> files { wav(48000, 2, song) };
    const Row row(files);
    const Mixed is = whole(row.night(files));
    CHECK_SAME(is.sound.size(), song.size());
    CHECK_SAME(is.limited, 0);
    const Numbers before = loudness(song, 48000, 2, 3.0), behind = loudness(is.sound, 48000, 2, 3.0);
    MemoryReader reader(files[0]);
    const double all = *measure(reader, 10, kNoStop)->loudness;
    std::string text;
    for (size_t i = 0; i < levels.size(); ++i) {
        const size_t end = i * 200 + 100; // of its twenty seconds
        const double was = before[end] - all, now = behind[end] - all;
        text += (text.empty() ? "" : ", ") + shown(was) + " to " + shown(now);
        CHECK(std::abs(now - was / 2.0) < 0.5);
    }
    const double wide = range(song, 48000, 2), narrow = range(is.sound, 48000, 2);
    note("against the whole song: " + text + "; loudness range " + shown(wide) + " to " + shown(narrow) + " LU");
    CHECK(narrow < 0.7 * wide);
}

TEST(inside_a_section_every_number_gets_the_same_gain_to_the_bit)
{
    // Eight channels, one of them for the bass only: one gain for all of them.
    const std::vector<Bytes> files { wav(48000, 8, made(48000, 8, 50.0, steps({ -16, 4, -8 }, 17.0))) };
    const Row row(files);
    const std::vector<Cue> night = row.night(files);
    const Mixed was = whole(row.cues), is = whole(night);
    CHECK_SAME(is.sound.size(), was.sound.size());
    CHECK_SAME(is.limited, 0);
    size_t moved = 0;
    for (size_t i = 0; i < is.sound.size() / 8; ++i) {
        const NightPlan::Level level = night[0].night->at(double(i) / 48000.0);
        const double gain = std::pow(10.0, level.gain / 20.0);
        moved += level.until * 48000.0 <= double(i) ? 1 : 0;
        for (size_t c = 0; c < 8; ++c)
            CHECK(is.sound[8 * i + c] == was.sound[8 * i + c] * gain);
    }
    const double share = 800.0 * double(moved) / double(is.sound.size());
    note(told(heldBy(*night[0].night, 50.0)) + "; it moves for " + shown(share) + " % of the song");
    CHECK(share > 5.0 && share < 30.0);
}

TEST(behind_a_jump_the_gain_is_what_playing_on_gives_to_the_bit)
{
    const std::vector<Bytes> files { wav(48000, 2, made(48000, 2, 60.0, steps({ 0, -20, 4, -12 }, 15.0))) };
    const Row row(files);
    const std::vector<Cue> night = row.night(files);
    const Mixed once = whole(night);
    size_t moving = 0;
    for (int64_t place = 777; place < 60 * kSecond; place += 4 * kSecond / 3) {
        const Case at("to frame " + std::to_string(place));
        const Mixed got = whole(night, {}, kSecond, place, uint64_t(place));
        CHECK(std::equal(got.sound.begin(), got.sound.end(), once.sound.begin() + place * 2));
        moving += night[0].night->at(double(place) / 48000.0).until * 48000.0 <= double(place) ? 1 : 0;
    }
    CHECK(moving > 5); // some of them land where the gain moves
    // The same in the player, whose output has another rate than the song: against the same jump without Night Mode.
    const Numbers song = made(44100, 2, 60.0, steps({ 0, -20, 4, -12 }, 15.0));
    const Bytes file = wav(44100, 2, song);
    const Planned plan = planOf(lineOf(file));
    for (const double second : { 0.0, 12.0, 15.5, 27.0, 29.5, 33.0, 46.0 }) {
        const Case at("to second " + shown(second));
        Numbers sounds[2];
        for (const bool on : { false, true }) {
            Player player(of(48000, 2));
            Wishes wish;
            wish.night = on;
            player.sound(wish);
            player.track(file, 1, int64_t(second * 44100.0), {}, lineOf(file));
            player.send(Kind::Play);
            sounds[on] = numbers(player.run(2 * kSecond), SampleType::F32);
            player.clean();
        }
        for (size_t i = size_t(kSecond); i < sounds[0].size(); i += 2) // behind the fade with which it begins
            if (!(std::abs(sounds[0][i]) <= 0.003))
                CHECK(std::abs(decibels(std::abs(sounds[1][i] / sounds[0][i])) - plan->at(second + double(i / 2) / 48000.0).gain) < 0.01);
    }
}

TEST(night_mode_gives_the_same_numbers_however_they_are_cut)
{
    for (const uint32_t rate : { 8000u, 44100u, 96000u }) {
        const Case at(std::to_string(rate) + " Hz");
        const std::vector<Bytes> files { wav(rate, 2, made(rate, 2, 20.0, steps({ -20, 8 }, 10.0))), wav(rate, 2, made(rate, 2, 10.0, steps({ -12 }, 10.0))) };
        const Row row(files);
        std::vector<Cue> night = row.night(files);
        night[1].goesOn = true;
        const Mixed once = whole(night);
        for (const uint64_t seed : { 2, 3, 4 })
            CHECK(whole(night, {}, kNever, 0, seed).sound == once.sound);
    }
}

TEST(a_step_back_at_night_gives_the_same_numbers_again)
{
    const std::vector<Bytes> files { wav(48000, 2, made(48000, 2, 20.0, [](double t) { return t < 10.0 ? -18.0 : std::fmod(t, 2.6) < 1.3 ? 10.0 : 26.0; })),
                                     wav(48000, 2, made(48000, 2, 10.0, steps({ -8 }, 1.0))) };
    const Row row(files);
    const Format format = row.format();
    for (const bool together : { true, false }) {
        std::vector<Cue> night = row.night(files);
        night[1].goesOn = together;
        const Mixed once = whole(night);
        CHECK(once.limited > 0); // the limiter works, too
        Finish finish(format, kSecond / 2);
        Random random(3);
        for (int i = 0; i < 24; ++i) {
            // Some where the plan moves, some from behind the join to before it, and some anywhere.
            const int64_t from[] { 8, 20, 0 }, within[] { 2 * kSecond, kSecond / 4, 28 * kSecond };
            const int64_t reached = from[i % 3] * kSecond + 1 + random.below(within[i % 3]);
            const int64_t place = std::max<int64_t>(reached - random.below(kSecond / 2), 0);
            const Case at("from " + std::to_string(reached) + " back to " + std::to_string(place));
            finish.begin(night, 0);
            mixOn(finish, format, reached);
            if (i % 2)
                CHECK(!finish.change(night)); // a change that changes nothing
            finish.back(place);
            const Mixed got = mixOn(finish, format, kSecond / 2);
            CHECK(std::equal(got.sound.begin(), got.sound.end(), once.sound.begin() + place * 2));
            CHECK(std::equal(got.seen.begin(), got.seen.end(), once.seen.begin() + place * 2));
        }
    }
}

TEST(night_mode_that_is_off_is_not_there)
{
    const Numbers song = made(48000, 2, 24.0, steps({ 6, -2 }, 12.0));
    const Bytes file = wav(48000, 2, song);
    const Line line = lineOf(file);
    const auto play = [&](const std::vector<std::pair<bool, int64_t>> &wishes) {
        Player player;
        Bytes all;
        player.track(file, 1, 0, {}, line);
        for (const auto &[on, frames] : wishes) {
            Wishes wish;
            wish.night = on;
            player.sound(wish);
            player.send(Kind::Play);
            const Bytes piece = player.run(frames);
            CHECK_SAME(player.state().wishes.night, on);
            all.insert(all.end(), piece.begin(), piece.end());
        }
        CHECK_SAME(player.state().pure, !wishes.back().first);
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
        return all;
    };
    const Bytes off = play({ { false, 5 * kSecond } }), on = play({ { true, 5 * kSecond } });
    CHECK_SAME(off.size(), on.size());
    CHECK(std::equal(off.begin(), off.end(), file.end() - ptrdiff_t(song.size() * 4)));
    CHECK(on != off);
    // It goes within a second or little more, and then every number is the song's own again.
    const Bytes both = play({ { true, 2 * kSecond }, { false, 3 * kSecond } });
    CHECK(!std::equal(both.begin(), both.begin() + 2 * kSecond * 8, off.begin()));
    CHECK(std::equal(both.begin() + (2 * kSecond + kSecond * 11 / 10) * 8, both.end(), off.begin() + (2 * kSecond + kSecond * 11 / 10) * 8));
}

// The gain of every frame that has a number to compare, in dB. The others have none.
Numbers gainsOfFrames(const Numbers &in, const Numbers &out)
{
    Numbers all;
    for (size_t i = 0; i < out.size(); i += 2)
        all.push_back(std::abs(in[i]) < 0.002 ? 1e9 : decibels(std::abs(out[i] / in[i])));
    return all;
}

// The most that it moves in a second, from one such frame to the next, between two frames of the sound.
double quickest(const Numbers &gains_, size_t from, size_t until, double rate = 48000.0)
{
    double most = 0.0;
    size_t last = 0;
    for (size_t i = from; i < std::min(until, gains_.size()); ++i)
        if (!(gains_[i] >= 1e8)) {
            if (last > 0)
                most = larger(most, std::abs(gains_[i] - gains_[last]) / double(i - last) * rate);
            last = i;
        }
    return most;
}

TEST(night_mode_comes_and_goes_within_a_second_and_without_a_step)
{
    const Numbers song = made(48000, 2, 60.0, steps({ -20, 6, -20, 0 }, 15.0));
    const Bytes file = wav(48000, 2, song);
    const Planned plan = planOf(lineOf(file));
    Player player(of(48000, 2));
    player.track(file, 1, 0, {}, lineOf(file));
    player.send(Kind::Play);
    Numbers out;
    Wishes wish;
    std::vector<std::pair<size_t, bool>> switches;
    for (const int64_t frames : { 5 * kSecond, 4 * kSecond, 3 * kSecond, kSecond / 2, kSecond / 3, 7 * kSecond, 6 * kSecond, 2 * kSecond, 8 * kSecond }) {
        const Numbers piece = numbers(player.run(frames), SampleType::F32);
        out.insert(out.end(), piece.begin(), piece.end());
        wish.night = !wish.night;
        player.sound(wish);
        switches.push_back({ out.size() / 2, wish.night });
    }
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
    const Numbers gain = gainsOfFrames(song, out);
    note("switched nine times, the gain never moved by more than " + shown(quickest(gain, 0, gain.size())) + " dB a second");
    CHECK(quickest(gain, 0, gain.size()) > 8.0 && quickest(gain, 0, gain.size()) < 40.0);
    size_t reached = 0;
    for (size_t i = 0; i + 1 < switches.size(); ++i)
        for (size_t at = switches[i].first + size_t(kSecond) * 11 / 10; at < switches[i + 1].first; ++at)
            if (gain[at] < 1e8) {
                CHECK(std::abs(gain[at] - (switches[i].second ? plan->at(double(at) / 48000.0).gain : 0.0)) < 1e-3);
                ++reached;
            }
    CHECK(reached > size_t(10 * kSecond));
}

TEST(a_line_that_comes_in_the_middle_of_a_song_is_gone_over_to_slowly)
{
    const Numbers song = made(48000, 2, 60.0, steps({ -14, 4, -14 }, 20.0));
    const Bytes file = wav(48000, 2, song);
    const Planned plan = planOf(lineOf(file));
    for (const int64_t second : { 6, 18, 25, 39 }) { // in the middle of a section, and beside a change
        const Case at("known at second " + std::to_string(second));
        Player player(of(48000, 2));
        Wishes wish;
        wish.night = true;
        player.sound(wish);
        player.track(file, 1);
        player.send(Kind::Play);
        Numbers got = numbers(player.run(second * kSecond), SampleType::F32);
        CHECK(player.state().pure); // nobody knows how loud it is, so nothing is done
        player.measured(1, {}, lineOf(file));
        const Numbers rest = numbers(player.run((58 - second) * kSecond), SampleType::F32);
        got.insert(got.end(), rest.begin(), rest.end());
        const Numbers gain = gainsOfFrames(song, got);
        CHECK(quickest(gain, 0, gain.size()) < 3.5);
        size_t there = 0;
        for (size_t i = size_t((second + 7) * kSecond); i < gain.size(); ++i)
            if (gain[i] < 1e8) {
                CHECK(std::abs(gain[i] - plan->at(double(i) / 48000.0).gain) < 1e-3);
                ++there;
            }
        CHECK(there > size_t(kSecond));
        CHECK_SAME(player.state().refused, uint64_t(0));
        player.clean();
    }
}

TEST(a_song_without_a_line_has_one_level)
{
    const Numbers song = made(48000, 2, 40.0, steps({ 0, -20 }, 20.0));
    const auto play = [&](const Loudness &known, Leveling leveling, bool &pure) {
        Player player(of(48000, 2));
        Wishes wish;
        wish.night = true;
        wish.leveling = leveling;
        player.sound(wish);
        player.track(wav(48000, 2, song), 1, 0, known);
        player.send(Kind::Play);
        const Numbers got = gains(song, numbers(player.run(38 * kSecond), SampleType::F32), 48000, 2);
        pure = player.state().pure;
        player.clean();
        const auto [low, high] = std::minmax_element(got.begin() + 10, got.end());
        CHECK(allNumbers(got) && *high - *low < 1e-3);
        return got[1000];
    };
    bool pure = false;
    CHECK(std::abs(play({}, Leveling::Off, pure)) < 1e-6 && pure);
    CHECK(std::abs(play(measuredAs(kWhole, 0.5), Leveling::Off, pure)) < 1e-6 && pure);
    // A quiet song of a loud album goes half of the way to it, but no further than its highest value allows.
    Loudness ofAlbum = measuredAs(-30.0, 0.05);
    ofAlbum.album.note(Loudness::Source::Measured, -18.0 + 20.0);
    CHECK(std::abs(play(ofAlbum, Leveling::Off, pure) - 5.0) < 1e-3 && !pure);
    ofAlbum.track.peak = 0.7;
    CHECK(std::abs(play(ofAlbum, Leveling::Off, pure) - (-1.0 - decibels(0.7))) < 1e-3);
    ofAlbum.track.peak = 0.0;
    CHECK(std::abs(play(ofAlbum, Leveling::Off, pure)) < 1e-6 && pure); // nobody knows how high it goes
    ofAlbum.track.peak = 0.05;
    CHECK(std::abs(play(ofAlbum, Leveling::Track, pure) - 12.0) < 1e-3); // it is as loud as the others then
}

TEST(music_that_goes_on_in_the_next_song_goes_over_from_plan_to_plan)
{
    // A quiet end before a loud beginning, and the other way round.
    const std::vector<Bytes> files { wav(48000, 2, made(48000, 2, 40.0, steps({ 4, -14 }, 20.0))), wav(48000, 2, made(48000, 2, 40.0, steps({ 4, -14 }, 20.0))),
                                     wav(48000, 2, made(48000, 2, 40.0, steps({ -14, 4 }, 20.0))), wav(48000, 2, made(48000, 2, 40.0, steps({ 4, -14 }, 20.0))) };
    const Row row(files);
    Numbers song;
    for (const Bytes &file : files) {
        const Numbers one = numbers({ file.end() - ptrdiff_t(40 * kSecond * 8), file.end() }, SampleType::F32);
        song.insert(song.end(), one.begin(), one.end());
    }
    for (const bool together : { true, false }) {
        const Case at(together ? "together" : "not together");
        std::vector<Cue> night = row.night(files);
        for (Cue &cue : night)
            cue.goesOn = together;
        const Mixed is = whole(night);
        CHECK_SAME(is.sound.size(), song.size());
        const Numbers gain = gainsOfFrames(song, is.sound);
        const double pace = together ? 3.0 : 400.0;
        CHECK(quickest(gain, 0, gain.size()) < pace * 1.02);
        for (size_t join = 1; join < files.size(); ++join) {
            const double before = night[join - 1].night->at(39.9).gain, behind = night[join].night->at(0.0).gain, length = std::abs(behind - before) / pace;
            const double begins = 40.0 * double(join) - (behind < before ? length : 0.0), ends = begins + length;
            const auto near_ = [&](double second) {
                auto i = size_t(second * 48000.0);
                while (gain[i] > 1e8)
                    ++i;
                return gain[i];
            };
            CHECK(std::abs(near_(begins - 0.01) - before) < 0.01 && std::abs(near_(ends + 0.01) - behind) < 0.01);
            CHECK(std::abs(near_((begins + ends) / 2.0) - (before + behind) / 2.0) < 0.5);
        }
    }
    // An album whose loudness is known: a quiet song of it stays quiet, and the join of a song that was only cut in two is
    // nowhere.
    const Numbers uncut = made(48000, 2, 60.0, steps({ -10 }, 60.0)), loud = made(48000, 2, 60.0, steps({ 4 }, 60.0));
    const size_t cut = size_t(31 * kSecond + 777) * 2;
    const std::vector<Bytes> halves { wav(48000, 2, { uncut.begin(), uncut.begin() + ptrdiff_t(cut) }), wav(48000, 2, { uncut.begin() + ptrdiff_t(cut), uncut.end() }) };
    const double all = *[&] { MemoryReader reader(wav(48000, 2, loud)); return measure(reader, 10, kNoStop)->loudness; }();
    const Row two(halves);
    std::vector<Cue> album = two.cues;
    for (size_t i = 0; i < 2; ++i)
        album[i].goesOn = true, album[i].night = planOf(lineOf(halves[i]), { .album = all });
    const Numbers gain = gains(uncut, whole(album).sound, 48000, 2);
    const auto [low, high] = std::minmax_element(gain.begin(), gain.end());
    note("a song 14 dB below its album is lifted by " + shown(*low) + " to " + shown(*high) + " dB on both sides of a cut");
    CHECK(allNumbers(gain) && *high - *low < 0.2 && std::abs(*low - 7.0) < 0.3);
}

TEST(songs_that_lie_over_each_other_are_as_loud_as_if_each_had_its_own_gain)
{
    // One ends quietly and the next one begins loud, and the other way round. Both have the same loudness as a whole.
    const Course down = steps({ 4, 4, -14 }, 20.0), up = steps({ -14, 4, 4 }, 20.0);
    for (const bool isLoud : { true, false }) {
        const Case at(isLoud ? "a loud beginning" : "a quiet one");
        const Numbers first = made(48000, 2, 60.0, isLoud ? down : up), second = made(48000, 2, 60.0, isLoud ? down : up, 0.0);
        const std::vector<Bytes> files { wav(48000, 2, first), wav(48000, 2, second) };
        const Row row(files);
        std::vector<Cue> night = row.night(files);
        night[1].join = { Join::Kind::Crossfade, 6.0 };
        std::vector<Cue> day = night;
        for (Cue &cue : day)
            cue.night.reset();
        const Mixed is = whole(night), was = whole(day);
        CHECK_SAME(is.sound.size(), was.sound.size());
        const double loudOne = isLoud ? night[1].night->at(0.0).gain : night[0].night->at(59.9).gain, other = isLoud ? night[0].night->at(59.9).gain : night[1].night->at(0.0).gain;
        double most = 0.0, last = 0.0, quick = 0.0;
        for (int64_t i = 54 * kSecond; i < 60 * kSecond; ++i) {
            const size_t frame = size_t(i) * 2;
            if (std::abs(was.sound[frame]) < 1e-3)
                continue;
            const double gain = decibels(std::abs(is.sound[frame] / was.sound[frame]));
            // What each of them is worth there: 18 dB lie between the two in the file.
            const double turn = double(i - 54 * kSecond) / double(6 * kSecond) * kTurn / 4.0;
            const double falls = std::cos(turn) * std::cos(turn), rises = std::sin(turn) * std::sin(turn);
            const double strong = isLoud ? rises : falls, weak = (isLoud ? falls : rises) * std::pow(10.0, -1.8);
            const double wanted = 10.0 * std::log10((strong * std::pow(10.0, loudOne / 10.0) + weak * std::pow(10.0, other / 10.0)) / (strong + weak));
            most = larger(most, std::abs(gain - wanted));
            if (i > 54 * kSecond + 100)
                quick = larger(quick, std::abs(gain - last));
            last = gain;
        }
        note("it is at most " + shown(most, 2) + " dB away from what both together would be with their own gains");
        CHECK(most < 0.5 && quick < 0.2);
    }
}

TEST(a_song_of_several_parts_has_one_plan)
{
    // The second part has another rate and begins in the middle of a loud section, behind whole packets of the first one.
    const auto part = [](uint32_t rate, double from, double seconds) {
        const Numbers sound = made(rate, 2, seconds, steps({ -16, 0, -12, 0 }, 15.0), from);
        Sound whole { rate, 2, 16, {} };
        for (const double value : sound)
            whole.samples.push_back(int32_t(std::lround(std::clamp(value, -1.0, 1.0) * 32767.0)));
        return whole;
    };
    const Bytes file = makeChangingFlac({ part(48000, 0.0, 22.016), part(44100, 22.016, 37.984) });
    const Line line = lineOf(file);
    CHECK_SAME(line.size(), size_t(240));
    const Planned plan = planOf(line);
    CHECK_SAME(heldBy(*plan, 60.0).size(), size_t(4));
    Numbers sounds[2];
    for (const bool on : { false, true }) {
        Player player(of(48000, 2));
        Wishes wish;
        wish.night = on;
        player.sound(wish);
        player.track(file, 1, 0, {}, line);
        player.send(Kind::Play);
        sounds[on] = numbers(player.run(58 * kSecond), SampleType::F32);
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
    }
    double most = 0.0;
    for (size_t i = 0; i < sounds[0].size(); i += 2)
        if (!(std::abs(sounds[0][i]) <= 0.004))
            most = larger(most, std::abs(decibels(std::abs(sounds[1][i] / sounds[0][i])) - plan->at(double(i / 2) / 48000.0).gain));
    note(told(heldBy(*plan, 60.0)) + "; at most " + shown(most, 4) + " dB beside it");
    CHECK(most < 0.01);
}

TEST(another_song_that_comes_after_all_moves_the_gain_without_a_step)
{
    // Quiet music, and behind it a loud song for which it is on its way down already. Then it is a quiet one after all, or the
    // other way round.
    const std::vector<Bytes> files { wav(48000, 2, made(48000, 2, 40.0, steps({ 4, -14 }, 20.0))), wav(48000, 2, made(48000, 2, 30.0, steps({ 4, -14 }, 15.0))),
                                     wav(48000, 2, made(48000, 2, 30.0, steps({ -14, 4 }, 15.0))) };
    const Row row(files);
    const Format format = row.format();
    std::vector<Cue> night = row.night(files);
    night[1].goesOn = night[2].goesOn = true;
    Finish finish(format, kSecond / 2);
    for (const double left : { 6.0, 2.0, 0.4 })
        for (const bool isLoud : { true, false }) {
            const Case at((isLoud ? "a loud song goes, " : "a loud song comes, ") + shown(left) + " s before the end");
            const std::vector<Cue> first { night[0], night[isLoud ? 1 : 2] }, second { night[0], night[isLoud ? 2 : 1] };
            finish.begin(first, 0);
            Mixed got = mixOn(finish, format, 40 * kSecond - int64_t(left * 48000.0));
            if (finish.change(second))
                finish.back(int64_t(got.depths.size()));
            const Mixed rest = mixOn(finish, format, 20 * kSecond);
            got.sound.insert(got.sound.end(), rest.sound.begin(), rest.sound.end());
            Row other({ files[0], files[isLoud ? 2 : 1] });
            const Numbers gain = gainsOfFrames(whole(other.cues).sound, got.sound);
            CHECK(quickest(gain, size_t(30 * kSecond), gain.size()) < 3.1);
            const Mixed always = whole(second);
            const size_t there = size_t(48 * kSecond) * 2;
            CHECK(std::equal(got.sound.begin() + ptrdiff_t(there), got.sound.end(), always.sound.begin() + ptrdiff_t(there)));
        }
}

TEST(night_mode_takes_a_small_part_of_one_core)
{
    const bool counts = effort() < 100; // a checked build is no measure
    std::string text;
    for (const uint32_t rate : { 48000u, 192000u }) {
        // Two songs lie over each other for as long as they may, and every frame has a gain of its own there.
        constexpr double kLong = 10.0, kOver = kLong / 2.0;
        const std::vector<Bytes> files { wav(rate, 2, made(rate, 2, kLong, steps({ 4 }, kLong))), wav(rate, 2, made(rate, 2, kLong, steps({ -14 }, kLong))) };
        const Row row(files);
        std::vector<Cue> night = row.cues;
        for (size_t i = 0; i < 2; ++i)
            night[i].night = planOf(lineOf(files[i]), { .album = kWhole });
        night[1].join = { Join::Kind::Crossfade, kOver };
        std::vector<Cue> day = night;
        for (Cue &cue : day)
            cue.night.reset();
        const double with = share(kOver, [&] { whole(night); }), without = share(kOver, [&] { whole(day); });
        text += (text.empty() ? "" : ", ") + std::to_string(rate / 1000) + " kHz " + shown(with - without, 2) + " %";
        CHECK(!counts || with - without < 8.0);
    }
    note("Night Mode while two songs lie over each other, of one core: " + text);
}

TEST(the_equalizer_and_the_speakers_change_nothing_for_night_mode)
{
    const std::vector<Bytes> files { wav(48000, 2, made(48000, 2, 30.0, steps({ -18, 6, -10 }, 10.0))) };
    const Row row(files);
    const std::vector<Cue> night = row.night(files);
    const Format format = row.format();
    Curve curve;
    CHECK(!curve.draw({ { 9, 6, 0, -3, 0, 0, 2, 0, 4, 8 }, {}, -14.0 }).failed());
    Room room;
    room.kind = Room::Kind::Headphones;
    room.crossfeed = 0.5;
    const Treatment others { std::make_shared<const Equalizer>(curve, 48000), std::make_shared<const Staging>(room, format) };
    const Mixed with = whole(night, others), without = whole(row.cues, others), alone = whole(night), none = whole(row.cues);
    CHECK_SAME(with.limited + without.limited + alone.limited, 0);
    CHECK(with.seen == without.seen && alone.seen == none.seen); // and the Visualizers see none of it
    double most = 0.0;
    for (size_t i = 0; i < none.sound.size(); ++i)
        if (!(std::abs(none.sound[i]) <= 1e-3 || std::abs(without.sound[i]) <= 1e-4))
            most = larger(most, std::abs(with.sound[i] / without.sound[i] - alone.sound[i] / none.sound[i]));
    CHECK(most < 1e-9);
    // One of them is changed on the way: the gain goes on as it was.
    Finish finish(format, kSecond / 2);
    finish.begin(night, 0);
    const int64_t place = 8 * kSecond + 17;
    mixOn(finish, format, 8 * kSecond + 20000);
    CHECK(finish.change(night, others));
    finish.warm(place - 1440);
    finish.back(place);
    const Mixed rest = mixOn(finish, format, 5 * kSecond);
    for (size_t i = 0; i < rest.sound.size(); ++i)
        if (const size_t from = size_t(place) * 2 + i; !(std::abs(without.sound[from]) <= 1e-3))
            CHECK(std::abs(rest.sound[i] / without.sound[from] - alone.sound[from] / none.sound[from]) < 1e-4);
}
