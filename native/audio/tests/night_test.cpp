// Night Mode: how unlike the places of a song are is halved, slowly and for all channels alike. Nothing jumps, nothing
// hisses, a loud place is caught before it comes, and off it is not there at all.
#include <functional>

#include "../src/engine/finish.h"
#include "../src/sound/night.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000;
constexpr double kWhole = -24.0; // LUFS: what a song below has where its level is 0 dB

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

// Songs behind one another in their own rate, as the mixer has them, but without its fades.
struct Row {
    Bell mixer, control;
    std::vector<Cue> cues;

    explicit Row(const std::vector<Bytes> &songs, double whole = kWhole)
    {
        for (const Bytes &song : songs) {
            const auto deck = std::make_shared<Deck>(std::make_shared<Song>(cues.size() + 1, Player::reading(song)), 0, mixer, control);
            while (!deck->ready())
                std::this_thread::yield();
            cues.push_back({ deck, nullptr, SpeakerMap(deck->format(), deck->format()), 1.0, {} });
            cues.back().whole = whole;
        }
    }
    Format format() const { return of(cues[0].deck->format().rate, cues[0].deck->format().channels); }
    Treatment night() const { return { nullptr, nullptr, std::make_shared<const Night>(format()) }; }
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

Mixed whole(const Row &row, const Treatment &treatment, int64_t most = kNever, int64_t from = 0, uint64_t seed = 1)
{
    Finish finish(row.format(), row.format().rate / 2);
    finish.begin(row.cues, from, treatment);
    return mixOn(finish, row.format(), most, seed);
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

// The furthest that two rows of dB are apart from the place `from` on, in hundredths of a second.
double apart(const Numbers &one, const Numbers &two, size_t from, size_t until = SIZE_MAX)
{
    until = std::min({ until, one.size(), two.size() });
    CHECK(from < until);
    double most = 0.0;
    for (size_t i = from; i < until; ++i)
        most = std::max(most, std::abs(one[i] - two[i]));
    return most;
}

// How fast a row of dB goes up and down at most, in dB a second. `over` so many hundredths of one.
std::pair<double, double> slopes(const Numbers &all, size_t from = 0, size_t over = 100)
{
    std::pair<double, double> most { 0.0, 0.0 };
    for (size_t i = from + over; i < all.size(); ++i) {
        most.first = std::max(most.first, 100.0 / double(over) * (all[i] - all[i - over]));
        most.second = std::max(most.second, 100.0 / double(over) * (all[i - over] - all[i]));
    }
    return most;
}

} // namespace

TEST(night_mode_halves_how_unlike_the_places_of_a_song_are)
{
    const std::vector<double> levels { 0, -14, -6, 4, -10, 6, -20, 0 };
    const Numbers song = made(48000, 2, 20.0 * double(levels.size()), steps(levels, 20.0));
    const Row row({ wav(48000, 2, song) });
    const Mixed is = whole(row, row.night());
    CHECK_SAME(is.sound.size(), song.size());
    CHECK_SAME(is.limited, 0);
    const Numbers before = loudness(song, 48000, 2, 3.0), behind = loudness(is.sound, 48000, 2, 3.0);
    std::string told;
    for (size_t i = 0; i < levels.size(); ++i) {
        const size_t end = (i + 1) * 200 - 30; // of its twenty seconds
        const double was = before[end] - kWhole, now = behind[end] - kWhole;
        told += (told.empty() ? "" : ", ") + shown(was) + " to " + shown(now);
        CHECK(std::abs(now - was / 2.0) < 1.2 && std::abs(now) < std::abs(was));
    }
    const double wide = range(song, 48000, 2), narrow = range(is.sound, 48000, 2);
    note("against the whole song: " + told + "; loudness range " + shown(wide) + " to " + shown(narrow) + " LU");
    CHECK(narrow < 0.7 * wide);
}

TEST(a_sudden_loud_place_is_caught_before_it_comes)
{
    std::string told;
    for (const double leap : { 12.0, 20.0, 30.0 }) {
        const Numbers song = made(48000, 2, 30.0, [leap](double t) { return t < 20.0 ? 4.0 - leap : 4.0; });
        const Row row({ wav(48000, 2, song) });
        const Numbers gain = gains(song, whole(row, row.night()).sound, 48000, 2);
        // The loud place begins at 2000. Nothing happens long before it, most of the way is gone when it begins, and what is
        // left goes slowly.
        const double before = gain[1950], at = gain[2000], behind = gain[2900];
        const double early = double(Night(of(48000, 2)).ahead()) / 480.0;
        told += (told.empty() ? "" : "; ") + shown(leap, 0) + " dB up: " + shown(before) + " dB before it, " + shown(at) + " as it begins, " + shown(behind) + " in the end";
        CHECK(std::abs(gain[2000 - size_t(early) - 2] - gain[1900]) < 0.3);
        CHECK(before > behind + 3.0 && at < behind + 2.8);
        for (size_t i = 2001; i < 2900; ++i)
            CHECK(gain[i] < at + 0.3);
        CHECK(slopes(gain).first < 1.5 && slopes(gain, 0, 10).second < 110.0);
    }
    note(told);
}

TEST(what_was_loud_comes_back_slowly_and_a_steady_sound_stays_steady)
{
    const Numbers song = made(48000, 2, 50.0, [](double t) { return t < 20.0 ? 2.0 : -20.0; });
    const Row row({ wav(48000, 2, song) });
    Numbers gain = gains(song, whole(row, row.night()).sound, 48000, 2);
    const double last = gain.back();
    gain.resize(gain.size() - 40); // there it hears that silence comes
    note("the silence behind the song takes " + shown(gain.back() - last, 2) + " dB from its last moment");
    CHECK(std::abs(gain.back() - last) < 0.5);
    const auto [up, down] = slopes(gain, 1500);
    CHECK(down < 0.1);
    note("behind a loud place the gain rises by " + shown(up, 2) + " dB a second at most and is there after "
         + shown(double(std::find_if(gain.begin() + 2000, gain.end(), [&](double is) { return is > gain.back() - 1.0; }) - gain.begin() - 2000) / 100.0) + " s");
    CHECK(up > 0.7 && up < 1.5);
    CHECK(gain[4000] > 8.0);
    // Beats, tones and noise that go on as they are.
    std::string told;
    Random random(4);
    for (const double tone_ : { 0.0, 30.0, 100.0, 1000.0 }) {
        Numbers steady;
        for (int64_t i = 0; i < 12 * kSecond; ++i) {
            const double is = tone_ > 0.0 ? 0.1 * std::sin(kTurn * tone_ * double(i) / double(kSecond)) : 0.1 * (2.0 * random.unit() - 1.0);
            steady.insert(steady.end(), 2, is);
        }
        const Row alone({ wav(48000, 2, steady) }, -10.0);
        const Numbers out = whole(alone, alone.night()).sound, moves = gains(steady, out, 48000, 2);
        const auto [low, high] = std::minmax_element(moves.begin() + 600, moves.end() - 100);
        CHECK(*high - *low < 0.1 && *low > 0.5);
        told += (told.empty() ? "" : ", ") + (tone_ > 0.0 ? shown(tone_, 0) + " Hz " : std::string("noise ")) + shown(*high - *low, 3) + " dB";
        if (tone_ == 0.0)
            continue;
        Numbers left;
        for (size_t i = 0; i < out.size(); i += 2)
            left.push_back(out[i]);
        const double added = addedToTone(left, size_t(6 * kSecond), tone_, 48000, 25.0);
        told += " (" + shown(added) + " dB added)";
        CHECK(added < -80.0);
    }
    note("a steady sound moves the gain by: " + told);
}

TEST(silence_is_not_lifted_and_a_song_still_ends)
{
    // Quiet music that dies away into hiss, hiss alone, and music again.
    const auto fades = [](double t) { return t < 15.0 ? -18.0 : t < 25.0 ? -18.0 - 6.0 * (t - 15.0) : -200.0; };
    Numbers song = made(48000, 2, 45.0, [&](double t) { return t < 40.0 ? fades(t) : -18.0; });
    Random random(3);
    for (double &value : song)
        value += 6e-5 * (2.0 * random.unit() - 1.0); // about -84 LUFS, 58 below the song
    const Row row({ wav(48000, 2, song) });
    const Mixed is = whole(row, row.night());
    const Numbers gain = gains(song, is.sound, 48000, 2), quiet = loudness(is.sound, 48000, 2, 0.4), was = loudness(song, 48000, 2, 0.4);
    CHECK(gain[1400] > 8.0);
    double highest = -200.0;
    for (size_t i = 160; i < 215; ++i) { // until the hiss covers it, every second is quieter than the one before
        CHECK(quiet[i] < quiet[i - 10] - 3.0);
        highest = std::max(highest, gain[i * 10]);
    }
    note("quiet music is lifted by " + shown(gain[1400]) + " dB, as it fades out by " + shown(highest) + " at most, the hiss behind it by "
         + shown(gain[2600]) + " after two seconds and " + shown(gain[3900], 2) + " later; it ends at " + shown(was[245]) + " LUFS and ends at " + shown(quiet[245]));
    CHECK(highest < 12.1 && gain[2600] < 6.0 && gain[3900] < 0.1);
    CHECK(gain[4010] > 6.0); // and it is there when the music is
    // Hiss alone is never lifted, and what is hardly louder only a little.
    const auto alone = [&](double loud) {
        Numbers hiss(size_t(10 * kSecond * 2));
        for (double &value : hiss)
            value = loud * (2.0 * random.unit() - 1.0);
        const Row only({ wav(48000, 2, hiss) });
        const Numbers off = whole(only, {}).sound, on = whole(only, only.night()).sound;
        return std::pair { gains(off, on, 48000, 2)[800], on == off };
    };
    CHECK(alone(6e-5).second);
    const double faint = alone(6.5e-4).first, soft = alone(2e-3).first;
    note("noise of " + shown(Weighing::toLoudness(6.5e-4 * 6.5e-4 * 2.0 / 3.0) - kWhole, 0) + " LU against the song is lifted by " + shown(faint) + " dB, and "
         + shown(20.0 * std::log10(2.0 / 0.65)) + " dB louder by " + shown(soft));
    CHECK(faint > 0.5 && faint < 6.0 && soft > 11.0);
}

TEST(a_pause_lifts_nothing_and_what_comes_behind_it_counts_by_itself)
{
    // Loud music, three seconds of hiss, and quiet music.
    Numbers song = made(48000, 2, 30.0, [](double t) { return t < 10.0 ? 6.0 : t < 13.0 || t > 25.0 ? -200.0 : -20.0; });
    Random random(3);
    for (double &value : song)
        value += 6e-5 * (2.0 * random.unit() - 1.0);
    const Row row({ wav(48000, 2, song) });
    const Numbers gain = gains(song, whole(row, row.night()).sound, 48000, 2);
    CHECK(gain[900] < -2.0);
    for (size_t i = 1000; i < 1250; ++i)
        CHECK(gain[i] < 0.0);
    CHECK(gain[1310] > 8.0); // it does not climb there for ten seconds
}

TEST(all_channels_get_one_gain_and_the_ear_decides)
{
    // Eight channels, one much louder than the others, and one that counts for nothing.
    const Course course = steps({ 0, -18, 4 }, 10.0);
    Numbers song = made(48000, 8, 30.0, course);
    for (size_t i = 0; i < song.size(); i += 8)
        song[i + 2] *= 2.0;
    const Row row({ wav(48000, 8, song) }, kWhole + 9.0);
    const Mixed is = whole(row, row.night());
    CHECK_SAME(is.limited, 0);
    double unlike = 0.0;
    for (size_t i = 0; i < song.size(); i += 8)
        for (size_t c = 1; c < 8 && std::abs(song[i]) > 1e-4; ++c)
            if (std::abs(song[i + c]) > 1e-4)
                unlike = std::max(unlike, std::abs(is.sound[i + c] / song[i + c] / (is.sound[i] / song[i]) - 1.0));
    CHECK(unlike < 1e-5);
    const Numbers gain = gains(song, is.sound, 48000, 8);
    CHECK(gain[1900] > 4.0 && gain[2900] < -1.0);
    // More deep bass than music: the ear hardly hears it, and neither does Night Mode.
    const Numbers music = made(48000, 2, 12.0, steps({ -12 }, 1.0));
    Numbers deep = music;
    for (size_t i = 0; i < deep.size(); ++i)
        deep[i] += 0.03 * std::sin(kTurn * 20.0 * double(i / 2) / double(kSecond));
    const Row one({ wav(48000, 2, music) }), other({ wav(48000, 2, deep) });
    const Numbers plain = gains(music, whole(one, one.night()).sound, 48000, 2), shaken = gains(deep, whole(other, other.night()).sound, 48000, 2);
    CHECK(apart(plain, shaken, 300, 1100) < 0.5);
}

TEST(night_mode_that_is_off_is_not_there)
{
    const Numbers song = made(48000, 2, 6.0, steps({ 0, -20 }, 3.0));
    const Bytes file = wav(48000, 2, song);
    const auto play = [&](const std::vector<std::pair<bool, int64_t>> &wishes) {
        Player player;
        Bytes all;
        player.track(file, 1);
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

TEST(night_mode_comes_and_goes_without_a_step)
{
    const Numbers song = made(48000, 2, 60.0, steps({ -20, 6, -20, 0 }, 15.0));
    const Bytes file = wav(48000, 2, song);
    Player player(of(48000, 2));
    player.track(file, 1, 0, measuredAs(kWhole));
    player.send(Kind::Play);
    Numbers out;
    Random random(2);
    Wishes wish;
    for (const int64_t frames : { 5 * kSecond, 4 * kSecond, 3 * kSecond, kSecond / 2, kSecond / 3, 7 * kSecond, 6 * kSecond, 2 * kSecond, 8 * kSecond }) {
        const Numbers piece = numbers(player.run(frames), SampleType::F32);
        out.insert(out.end(), piece.begin(), piece.end());
        wish.night = !wish.night;
        player.sound(wish);
    }
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
    // Frame by frame: where there is something to compare, the gain never moves by more than its way of 12 dB in a second.
    double last = 0.0, most = 0.0;
    size_t since = 0;
    for (size_t i = 0; i < out.size(); i += 2) {
        if (std::abs(song[i]) < 0.002)
            continue;
        const double gain = decibels(std::abs(out[i] / song[i]));
        if (since > 0)
            most = std::max(most, std::abs(gain - last) / double(i - since) * 2.0 * double(kSecond));
        last = gain, since = i;
    }
    note("switched nine times, the gain never moved by more than " + shown(most) + " dB a second");
    CHECK(most > 8.0 && most < 70.0);
}

TEST(night_mode_switched_on_becomes_what_it_had_always_been)
{
    const Numbers song = made(48000, 2, 70.0, [](double t) { return -10.0 + 10.0 * std::sin(t / 4.0); });
    const Row row({ wav(48000, 2, song) });
    const Format format = row.format();
    const Treatment night = row.night();
    const Numbers wanted = gains(song, whole(row, night).sound, 48000, 2);
    Finish finish(format, kSecond / 2);
    finish.begin(row.cues, 0, {});
    Mixed got = mixOn(finish, format, 20 * kSecond);
    CHECK(finish.change(row.cues, night));
    const int64_t place = 20 * kSecond - 20011;
    finish.warm(place - 1440);
    finish.back(place);
    const Mixed rest = mixOn(finish, format, kNever);
    got.sound.resize(size_t(place) * 2);
    got.sound.insert(got.sound.end(), rest.sound.begin(), rest.sound.end());
    CHECK_SAME(got.sound.size(), song.size());
    const Numbers is = gains(song, got.sound, 48000, 2);
    CHECK(apart(is, Numbers(is.size(), 0.0), 0, 1950) < 1e-6);
    note("switched on on the way it is " + shown(apart(is, wanted, 2065), 2) + " dB away from what it had been from the start when it is there, "
         + shown(apart(is, wanted, 2500), 3) + " dB five seconds later and " + shown(apart(is, wanted, 4000), 6) + " dB after twenty");
    CHECK(apart(is, wanted, 2065) < 1.5 && apart(is, wanted, 2500) < 0.2 && apart(is, wanted, 4000) < 1e-3);
}

TEST(night_mode_gives_the_same_numbers_however_they_are_cut)
{
    for (const uint32_t rate : { 8000u, 44100u, 96000u }) {
        const Case at(std::to_string(rate) + " Hz");
        const Row row({ wav(rate, 2, made(rate, 2, 8.0, steps({ -20, 8, -60, 0 }, 2.0))) });
        const Mixed once = whole(row, row.night());
        for (const uint64_t seed : { 2, 3, 4 })
            CHECK(whole(row, row.night(), kNever, 0, seed).sound == once.sound);
    }
}

TEST(behind_a_jump_night_mode_is_near_where_playing_on_would_have_brought_it)
{
    const Numbers song = made(48000, 2, 60.0, steps({ 0, -20, 4, -12 }, 15.0));
    const Row row({ wav(48000, 2, song) });
    const Numbers on = gains(song, whole(row, row.night()).sound, 48000, 2);
    double first = 0.0, later = 0.0;
    for (const int64_t second : { 10, 25, 40, 55 }) {
        const Case at("to second " + std::to_string(second));
        const Mixed got = whole(row, row.night(), 4 * kSecond, second * kSecond);
        const Numbers is = gains({ song.begin() + second * kSecond * 2, song.end() }, got.sound, 48000, 2);
        const Numbers was(on.begin() + second * 100, on.end());
        first = std::max(first, apart(is, was, 0, 50));
        later = std::max(later, apart(is, was, 300));
        CHECK(std::max(slopes(is, 0, 10).first, slopes(is, 0, 10).second) < 4.0); // it does not find its way while somebody listens
    }
    note("behind a jump the gain is " + shown(first, 2) + " dB away from what it would have been, after three seconds " + shown(later, 2));
    CHECK(first < 1.0 && later < 0.5);
}

TEST(a_step_back_at_night_gives_the_same_numbers_again)
{
    const Numbers song = made(48000, 2, 14.0, [](double t) { return std::fmod(t, 2.6) < 1.3 ? -18.0 : 30.0; });
    const Row row({ wav(48000, 2, song), wav(48000, 2, made(48000, 2, 6.0, steps({ 6 }, 1.0))) });
    const Format format = row.format();
    const Treatment night = row.night();
    const Mixed once = whole(row, night);
    CHECK(once.limited > 0); // the limiter works, too
    Finish finish(format, kSecond / 2);
    Random random(3);
    for (int i = 0; i < 12; ++i) {
        const int64_t reached = 1 + random.below(17 * kSecond), place = std::max<int64_t>(reached - random.below(kSecond / 2), 0);
        const Case at("from " + std::to_string(reached) + " back to " + std::to_string(place));
        finish.begin(row.cues, 0, night);
        mixOn(finish, format, reached);
        finish.back(place);
        const Mixed got = mixOn(finish, format, kSecond / 2);
        CHECK(std::equal(got.sound.begin(), got.sound.end(), once.sound.begin() + place * 2));
        CHECK(std::equal(got.seen.begin(), got.seen.end(), once.seen.begin() + place * 2));
    }
}

TEST(another_song_that_comes_after_all_moves_the_gain_without_a_step)
{
    // Quiet music, and behind it a loud song that is already on its way to the ear, or nothing. Then it is a quiet one after all.
    const Numbers quiet = made(48000, 2, 8.0, steps({ -20 }, 1.0)), loud = made(48000, 2, 8.0, steps({ 8 }, 1.0));
    const Row row({ wav(48000, 2, quiet), wav(48000, 2, loud), wav(48000, 2, made(48000, 2, 8.0, steps({ -20 }, 1.0), 8.0)) });
    const Format format = row.format();
    const Treatment night = row.night();
    const std::vector<Cue> second { row.cues[0], row.cues[2] };
    Finish finish(format, kSecond / 2);
    const std::vector<std::pair<int64_t, bool>> cases { { 1500, true }, { 5000, true }, { 9000, true }, { 300, false }, { 9000, false } };
    for (const auto &[early, isLoud] : cases) {
        const Case at((isLoud ? "a loud song, " : "nothing, ") + std::to_string(early) + " frames before the end");
        finish.begin({ row.cues.begin(), row.cues.begin() + (isLoud ? 2 : 1) }, 0, night);
        Mixed got = mixOn(finish, format, 8 * kSecond + (isLoud ? 100 : 0));
        const int64_t place = 8 * kSecond - early;
        const double was = decibels(std::abs(got.sound[size_t(place) * 2 - 480] / quiet[size_t(place) * 2 - 480]));
        CHECK(finish.change(second, night));
        finish.warm(place - 1440);
        finish.back(place);
        const Mixed rest = mixOn(finish, format, 3 * kSecond);
        got.sound.resize(size_t(place) * 2);
        got.sound.insert(got.sound.end(), rest.sound.begin(), rest.sound.end());
        const Numbers song = made(48000, 2, 16.0, steps({ -20 }, 1.0)), is = gains(song, got.sound, 48000, 2);
        CHECK((!isLoud || was < is.back() - 0.5) && std::abs(is[size_t(place / 480) + 2] - was) < 3.0);
        CHECK(slopes(is, 300, 10).first < 110.0);
        finish.begin(second, 0, night);
        const Numbers always = gains(song, mixOn(finish, format, 11 * kSecond).sound, 48000, 2);
        CHECK(apart(is, always, size_t(place / 480) + 30) < 0.05 && is.back() > 8.0);
    }
}

TEST(the_equalizer_and_the_speakers_change_nothing_for_night_mode)
{
    const Numbers song = made(48000, 2, 16.0, steps({ -18, 6, -10 }, 5.0));
    const Row row({ wav(48000, 2, song) });
    const Format format = row.format();
    Curve curve;
    CHECK(!curve.draw({ { 9, 6, 0, -3, 0, 0, 2, 0, 4, 8 }, {}, -14.0 }).failed());
    Room room;
    room.kind = Room::Kind::Headphones;
    room.crossfeed = 0.5;
    Treatment others { std::make_shared<const Equalizer>(curve, 48000), std::make_shared<const Staging>(room, format), nullptr }, all = others;
    all.night = row.night().night;
    const Mixed with = whole(row, all), without = whole(row, others), alone = whole(row, row.night()), none = whole(row, {});
    CHECK_SAME(with.limited + without.limited + alone.limited, 0);
    CHECK(with.seen == without.seen && alone.seen == none.seen); // and the Visualizers see none of it
    double most = 0.0;
    for (size_t i = 0; i < song.size(); ++i)
        if (std::abs(none.sound[i]) > 1e-3 && std::abs(without.sound[i]) > 1e-4)
            most = std::max(most, std::abs(with.sound[i] / without.sound[i] - alone.sound[i] / none.sound[i]));
    CHECK(most < 1e-9);
    // One of them is changed on the way: the gain goes on as it was.
    Finish finish(format, kSecond / 2);
    finish.begin(row.cues, 0, row.night());
    const int64_t place = 6 * kSecond + 17;
    mixOn(finish, format, 6 * kSecond + 20000);
    CHECK(finish.change(row.cues, all));
    finish.warm(place - 1440);
    finish.back(place);
    const Mixed rest = mixOn(finish, format, 5 * kSecond);
    for (size_t i = 0; i < rest.sound.size(); ++i)
        if (const size_t from = size_t(place) * 2 + i; std::abs(without.sound[from]) > 1e-3)
            CHECK(std::abs(rest.sound[i] / without.sound[from] - alone.sound[from] / song[from]) < 1e-4);
}

TEST(songs_that_belong_together_are_one_at_night)
{
    // An album goes on from a loud song into a quiet one, and the last seconds of the first are as quiet as the second.
    const Course course = [](double t) { return t < 20.0 ? 0.0 : -15.0; };
    const Numbers song = made(48000, 2, 60.0, course);
    const auto cut = [&](size_t from, size_t to) { return wav(48000, 2, { song.begin() + ptrdiff_t(from * 2), song.begin() + ptrdiff_t(to * 2) }); };
    const size_t join = size_t(30 * kSecond + 777);
    const auto play = [&](double first, double second, std::optional<double> album, bool together, Leveling leveling) {
        Player player(of(48000, 2));
        Wishes wish;
        wish.night = true;
        wish.leveling = leveling;
        player.sound(wish);
        Loudness one = measuredAs(first, 0.2), two = measuredAs(second, 0.2);
        if (album)
            one.album.note(Loudness::Source::Measured, -18.0 - *album), two.album.note(Loudness::Source::Measured, -18.0 - *album);
        player.track(cut(0, join), 1, 0, one);
        player.next(cut(join, song.size() / 2), 2, 1, together, two);
        player.send(Kind::Play);
        const Numbers got = numbers(player.run(60 * kSecond), SampleType::F32);
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
        return gains(song, got, 48000, 2);
    };
    const size_t at = join / 480;
    const Numbers uncut = play(kWhole, kWhole, std::nullopt, true, Leveling::Off);
    // The album's loudness is known: the join is nowhere.
    const Numbers album = play(kWhole + 1.0, kWhole - 14.0, kWhole, true, Leveling::Off);
    CHECK(apart(uncut, album, 0) < 1e-3);
    // Only the songs' own ones are: it goes over from the one to the other so slowly that nobody hears it.
    const Numbers slowly = play(kWhole, kWhole - 14.0, std::nullopt, true, Leveling::Off);
    CHECK(apart(uncut, slowly, 0, at - 40) < 1e-6);
    const auto [up, down] = slopes(slowly, at - 40);
    CHECK(down < 0.7 && slowly.back() < uncut.back() - 3.0);
    // They have nothing to do with each other: the second one counts by itself from its first frame on.
    const Numbers apart_ = play(kWhole, kWhole - 14.0, std::nullopt, false, Leveling::Off);
    CHECK(apart_[at + 300] < uncut[at + 300] - 3.0);
    // Whatever is done to a song's level, Night Mode does the same to it.
    const Numbers louder = play(kWhole, kWhole, std::nullopt, false, Leveling::Track);
    for (size_t i = 0; i < louder.size(); ++i)
        CHECK(std::abs(louder[i] - uncut[i] - (-18.0 - kWhole)) < 1e-3);
    note("an album whose songs are only known by themselves moves the gain by " + shown(std::max(up, down), 2) + " dB a second at a join");
}

TEST(a_loudness_that_is_known_late_moves_night_mode_slowly)
{
    const Numbers song = made(48000, 2, 40.0, steps({ 0 }, 1.0));
    Player player(of(48000, 2));
    Wishes wish;
    wish.night = true;
    player.sound(wish);
    player.track(wav(48000, 2, song), 1);
    player.send(Kind::Play);
    Numbers got = numbers(player.run(10 * kSecond), SampleType::F32);
    player.measured(1, measuredAs(kWhole));
    const Numbers rest = numbers(player.run(28 * kSecond), SampleType::F32);
    got.insert(got.end(), rest.begin(), rest.end());
    const Numbers gain = gains(song, got, 48000, 2);
    const auto [up, down] = slopes(gain, 900);
    note("a song of " + shown(kWhole, 0) + " LUFS that nobody knows is changed by " + shown(gain[900]) + " dB, and once it is known by " + shown(gain.back())
         + "; that takes " + shown(std::max(up, down), 2) + " dB a second at most");
    CHECK(gain[900] > 4.0 && std::abs(gain.back()) < 0.7 && down < 1.0);
    CHECK_SAME(player.state().refused, uint64_t(0));
    player.clean();
}

TEST(night_mode_looks_no_further_ahead_than_the_reel_can_go_back)
{
    double furthest = 0.0;
    for (const uint32_t rate : { 8000u, 11025u, 22050u, 32000u, 44100u, 48000u, 88200u, 96000u, 176400u, 192000u, 384000u, 768000u }) {
        const Case at(std::to_string(rate) + " Hz");
        const Night night(of(rate, 2));
        CHECK(4096 % night.step() == 0 && night.step() * 40 <= int64_t(rate));
        const double ahead = double(night.ahead()) / rate;
        CHECK(ahead > 0.2 && ahead < 0.3);
        // Half a second is mixed, and the speakers and the limiter look a little ahead, too.
        double most = 0.0;
        for (const double metres : { 0.0, 12.3 })
            for (const Room::Upmix upmix : { Room::Upmix::Off, Room::Upmix::Surround }) {
                Room room;
                room.upmix = upmix;
                room.crossover = 40.0;
                room.places[0].distance = metres;
                const Staging staging(room, of(rate, 8));
                Limiter limiter(rate, 8);
                most = std::max(most, 0.5 + ahead + double(staging.ahead() + limiter.ahead()) / rate);
            }
        CHECK(most < 1.0);
        furthest = std::max(furthest, most);
    }
    // So far it is with all of them together. A song that ended in between, at another rate, is still there after a step back.
    CHECK(furthest > 0.9);
    const Row row({ wav(48000, 2, made(48000, 2, 3.0, steps({ -10 }, 1.0))), wav(48000, 2, made(48000, 2, 3.0, steps({ 0 }, 1.0))) });
    const Format format = row.format();
    std::vector<Cue> cues = row.cues;
    cues[1].join = { Join::Kind::Crossfade, 0.02 };
    Treatment all { nullptr, nullptr, row.night().night };
    Room room;
    room.crossover = 40.0;
    room.upmix = Room::Upmix::Surround;
    room.kind = Room::Kind::Seven;
    const Format wide = of(48000, 8);
    for (Cue &cue : cues)
        cue.map = SpeakerMap(cue.deck->format(), wide);
    all.staging = std::make_shared<const Staging>(room, wide);
    all.night = std::make_shared<const Night>(wide);
    CHECK(format.channels == 2 && all.staging->ahead() + all.night->ahead() > kSecond * 2 / 5);
    Finish finish(wide, kSecond / 2);
    finish.begin(cues, 0, all);
    const Mixed once = mixOn(finish, wide, kNever);
    for (int i = 0; i < 4; ++i) {
        const int64_t place = 3 * kSecond - 3000 * i - 1100, reached = place + kSecond / 2 - 10;
        const Case at("back to " + std::to_string(place));
        finish.begin(cues, 0, all);
        mixOn(finish, wide, reached);
        CHECK(finish.holds() == 2);
        cues[1].join.seconds += 1e-9; // nothing that is heard, but the reel has to go back, too
        CHECK(finish.change(cues, all));
        finish.back(place);
        const Mixed got = mixOn(finish, wide, kSecond);
        CHECK(std::equal(got.sound.begin(), got.sound.end(), once.sound.begin() + place * 8));
    }
}

TEST(night_mode_takes_a_small_part_of_one_core)
{
    const bool counts = effort() < 100; // a checked build is no measure
    const double seconds = counts ? 4.0 : 0.1;
    constexpr int64_t kPiece = 4096;
    Random random(3);
    std::string told;
    for (const auto &[rate, channels] : { std::pair { 48000u, 2u }, std::pair { 192000u, 2u }, std::pair { 192000u, 8u } }) {
        const auto night = std::make_shared<const Night>(of(rate, channels));
        NightLevels levels;
        levels.begin(night, 3 * int64_t(rate));
        Numbers sound(size_t(kPiece) * channels), piece;
        for (double &value : sound)
            value = 0.4 * random.unit() - 0.2;
        int64_t place = 0;
        const double part = share(seconds, [&] {
            for (int64_t done = 0; done < int64_t(seconds * rate); done += kPiece, place += kPiece) {
                while (levels.needs(place + kPiece))
                    levels.hear(sound.data() + size_t(levels.heard() % kPiece) * channels, -20.0);
                piece = sound;
                levels.pass(piece.data(), channels, kPiece, place);
            }
        });
        told += (told.empty() ? "" : ", ") + std::to_string(rate / 1000) + " kHz " + (channels == 2 ? "stereo " : "in eight channels ") + shown(part, 2) + " %";
        CHECK(piece != sound && (!counts || part < 2.0));
    }
    note("Night Mode, of one core: " + told);
}
