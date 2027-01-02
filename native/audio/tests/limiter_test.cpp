// Nothing passes full scale, and what stays within it is not touched: the limiter alone, behind a reel, and in the player.
#include "../src/engine/finish.h"
#include "../src/measure.h"
#include "../src/sound/filters.h"
#include "../src/sound/limiter.h"
#include "../src/sound/true_peak.h"
#include "alone.h"
#include "pretended.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000;

struct Limited {
    Numbers sound;
    std::vector<uint8_t> changed; // frame by frame
};

// All of a sound through a new limiter, in pieces of changing size, and every frame back in its place. `exact`: its numbers are
// to stay as they are.
Limited limited(Numbers sound, uint32_t channels, uint32_t rate, uint64_t seed = 1, bool exact = false)
{
    Limiter limiter(rate, channels);
    Random random(seed);
    sound.resize(sound.size() + size_t(limiter.ahead()) * channels, 0.0);
    const auto frames = int64_t(sound.size() / channels);
    Limited out { {}, std::vector<uint8_t>(size_t(frames)) };
    const std::vector<uint8_t> all(size_t(Limiter::kMostFed), uint8_t(1));
    for (int64_t done = 0; done < frames;) {
        const int64_t count = std::min(1 + random.below(Limiter::kMostFed), frames - done);
        limiter.pass(sound.data() + size_t(done) * channels, count, exact ? all.data() : nullptr, out.changed.data() + done, nullptr);
        done += count;
    }
    out.sound.assign(sound.begin() + ptrdiff_t(limiter.ahead() * channels), sound.end());
    out.changed.erase(out.changed.begin(), out.changed.begin() + ptrdiff_t(limiter.ahead()));
    return out;
}

// A song in 16 bits that reaches full scale all the time.
Sound full(double seconds, uint64_t seed = 1, uint32_t rate = 48000)
{
    Sound sound = makeLoud(rate, 2, 16, int64_t(seconds * rate), seed);
    for (int32_t &sample : sound.samples)
        sample = int32_t(int64_t(sample) * 32767 / 24099);
    return sound;
}

Numbers numbersOf(const Sound &sound)
{
    Numbers all;
    for (const int32_t sample : sound.samples)
        all.push_back(double(sample) / 32768.0);
    return all;
}

// How high a sound goes between its samples: at 32 places, each from 128 of them. The core looks at four, each from 24.
double heightOf(const Numbers &sound, uint32_t channels = 1)
{
    constexpr uint32_t kPlaces = 32, kFrom = 128;
    std::vector<double> rows(size_t(kPlaces) * kFrom);
    for (uint32_t place = 0; place < kPlaces; ++place)
        lowPass(&rows[size_t(place) * kFrom], kFrom, 1.0, double(place) / kPlaces, 90.0);
    double most = 0.0;
    for (uint32_t c = 0; c < channels; ++c) {
        Numbers one;
        for (size_t i = c; i < sound.size(); i += channels)
            one.push_back(sound[i]);
        for (size_t i = 0; i + kFrom <= one.size(); ++i)
            for (uint32_t place = 0; place < kPlaces; ++place)
                most = larger(most, std::abs(dot(&one[i], &rows[size_t(place) * kFrom], kFrom)));
    }
    return most;
}

// The limiter's filter reads what lies between two samples wrong by so much at most, up to 0.42 of the rate (computed from its
// weights: 0.034 dB).
const double kReads = std::pow(10.0, 0.04 / 20.0);

// A song that was made as loud as it goes: tones up to 15 kHz and a beat, cut off at full scale in its studio. No sample is too
// high, and between them it goes beyond.
Numbers master(uint32_t rate, double seconds)
{
    Numbers sound;
    for (int64_t i = 0; i < int64_t(seconds * rate); ++i) {
        const double t = double(i) / rate, beat = std::exp(-12.0 * std::fmod(t, 0.25));
        double value = 0.9 * std::sin(kTurn * 110.0 * t) + 1.4 * beat * std::sin(kTurn * 62.0 * t);
        for (const double frequency : { 1870.0, 5210.0, 9300.0, 15100.0 })
            if (frequency < 0.45 * rate)
                value += (0.2 + 0.35 * beat) * std::sin(kTurn * frequency * t + frequency);
        sound.push_back(std::clamp(value, -1.0, 1.0));
    }
    return sound;
}

// Two samples up, two down, as in a tone a quarter of the rate high: 3 dB more between them than in them.
Sound corners(double seconds, uint32_t rate = 48000)
{
    Sound sound { rate, 2, 16, {} };
    for (int64_t i = 0; i < int64_t(seconds * rate) * 2; ++i)
        sound.samples.push_back((i / 4) % 2 ? -32767 : 32767);
    return sound;
}

} // namespace

TEST(nothing_passes_full_scale_and_only_what_is_near_it_is_changed)
{
    for (const uint32_t rate : { 1000u, 2205u, 8000u, 44100u, 192000u })
        for (const uint32_t channels : { 1u, 2u, 6u }) {
            const Case at(std::to_string(rate) + " Hz, " + std::to_string(channels) + " channels");
            // Quiet, a single peak, quiet, loud noise, steps, a tone up to full scale, and at the end loud up to the last frame.
            Random random(rate + channels);
            Numbers sound;
            const int64_t part = rate / 4;
            for (int64_t i = 0; i < 7 * part; ++i)
                for (uint32_t c = 0; c < channels; ++c) {
                    const double noise = 2.0 * random.unit() - 1.0;
                    switch (i / part) {
                    case 0: sound.push_back(0.5 * noise); break;
                    case 1: sound.push_back(i == part + 17 && c + 1 == channels ? -3.7 : 0.5 * noise); break;
                    case 2: sound.push_back(3.0 * noise); break;
                    case 3: sound.push_back((i / 50) % 2 ? 1.2 : -1.3); break;
                    case 4: sound.push_back(std::sin(double(i) * 0.05)); break;
                    default: sound.push_back(1.5 * noise); break;
                    }
                }
            const Limited got = limited(sound, channels, rate);
            CHECK(got.sound.size() == sound.size());
            CHECK(highestOf(got.sound) <= 1.0);
            const int64_t first = std::find(got.changed.begin(), got.changed.end(), uint8_t(1)) - got.changed.begin();
            CHECK(first >= part + 17 - Limiter(rate, channels).ahead() && first <= part + 17);
            for (size_t i = 0; i < got.changed.size(); ++i) {
                double level = -1.0;
                for (size_t k = i * channels; k < (i + 1) * channels; ++k) {
                    if (!got.changed[i])
                        CHECK_SAME(got.sound[k], sound[k]);
                    if (std::abs(sound[k]) < 0.01)
                        continue;
                    const double is = got.sound[k] / sound[k]; // the same for every channel: nothing moves in the room
                    CHECK(is > 0.0 && is <= 1.0 && (level < 0.0 || std::abs(is - level) < 1e-12));
                    level = is;
                }
            }
            for (uint64_t seed = 2; seed < 5; ++seed)
                CHECK(limited(sound, channels, rate, seed).sound == got.sound); // however it is cut
        }
}

TEST(a_sound_that_ends_at_full_scale_between_its_samples_too_goes_through_bit_for_bit)
{
    Reason reason;
    auto reader = openFile(SRPSS_AUDIO_RECORDED, kNoStop, reason);
    const auto track = reader ? Track::open(std::move(reader), reason) : nullptr;
    if (!track)
        fail("open", 0, reason.text);
    Numbers music = numbers(readOn(*track), track->format().type);
    TruePeak peak;
    peak.begin(track->format().rate, track->format().channels);
    for (size_t i = 0; i < music.size(); i += 4096 * track->format().channels)
        peak.feed(&music[i], std::min<int64_t>(4096, int64_t(music.size() - i) / track->format().channels));
    peak.finish();
    const double most = peak.highest() * (1.0 + 1e-6); // it counts in 32 bits
    CHECK(most > highestOf(music));
    for (double &value : music)
        value /= most;
    const Limited played = limited(music, track->format().channels, track->format().rate);
    CHECK(played.sound == music);
    CHECK(std::none_of(played.changed.begin(), played.changed.end(), [](uint8_t is) { return is != 0; }));
}

// How far the sound still goes beyond full scale after the limiter, in the worst phase. What it cannot see is counted before: a
// top in the middle between two of the places it looks at (ITU-R BS.1770-4, annex 2, appendix 1: the cosine of half the way), and
// what its filter reads wrong: kReads, and at 20 of 44.1 kHz 0.72 dB (computed from its weights). A song has tones up to 20 kHz.
TEST(what_lies_between_two_samples_stays_within_full_scale)
{
    for (const uint32_t rate : { 8000u, 44100u, 48000u, 88200u, 96000u, 176400u, 192000u }) {
        const Case at(std::to_string(rate) + " Hz");
        const double places = rate < 80000 ? 4 : rate < 160000 ? 2 : 1;
        const auto unseen = [&](double part) { return -decibels(std::cos(kTurn / 2.0 * part / places)) + (part < 0.42 ? decibels(kReads) : 0.72); };
        double before = -200, after = -200, nearest = -200;
        for (const double frequency : { 100.0, 0.125 * rate, 0.25 * rate, 1000.0, 5000.0, 10000.0, 12000.0, 15000.0, 18000.0, 0.4266 * rate, 20000.0 }) {
            const double part = frequency / rate;
            if (part > 0.46 || frequency > 20000.0)
                continue;
            for (const double phase : { 0.0, 0.125, 0.25, 0.375, 0.5 }) { // of a frame: a top lies on one, in the middle, or between two places
                Numbers sound;
                for (int64_t i = 0; i < int64_t(rate); ++i)
                    sound.push_back(1.41 * std::cos(kTurn * part * (double(i) + phase)));
                Numbers clean; // it ends slowly: a tone that is cut off rings, and rises
                for (int64_t i = 0; i < int64_t(rate) / 5; ++i)
                    clean.push_back(sound[size_t(i)] / 1.41001 * std::min({ 1.0, double(i) / (0.02 * rate), double(int64_t(rate) / 5 - i) / (0.02 * rate) }));
                CHECK(limited(clean, 1, rate).sound == clean);
                const auto height = [&](bool exact) {
                    const Numbers got = limited(sound, 1, rate, 1, exact).sound;
                    CHECK(highestOf(got) <= 1.0);
                    return decibels(heightOf(Numbers(got.end() - 3000, got.end() - 200)));
                };
                const double most = unseen(part), is = height(false);
                before = larger(before, height(true)), after = larger(after, is), nearest = larger(nearest, is - most);
                if (is > most)
                    fail("between two samples", 0, shown(frequency, 0) + " Hz goes " + shown(is, 3) + " dB beyond, " + shown(most, 3) + " are seen by nobody");
            }
        }
        const Numbers song = master(rate, 2.0);
        const Limited played = limited(song, 1, rate);
        const double cut = decibels(heightOf(song)), now = decibels(heightOf(played.sound));
        note("tones 3 dB too loud go beyond full scale by " + shown(before, 2) + " dB where only samples are looked at, now by " + shown(after, 2)
             + " (" + shown(-nearest, 2) + " below what nobody can see); a song cut off at full scale by " + shown(cut, 2) + ", now by " + shown(now, 2));
        CHECK(cut > 0.5 || rate > 160000);
        // From 176.4 kHz on it looks at the samples alone, and the edges of such a cut reach far above what anybody hears.
        CHECK(now < unseen(std::min(20000.0 / rate, 0.45)) || places < 2);
    }
}

// What is too high is found also where the frames that show it come in another piece, and all behind it is silence.
TEST(a_peak_at_the_end_of_a_piece_is_not_forgotten)
{
    for (const double value : { 1.5, 0.9 }) { // the second goes to 1.14 between two samples
        std::vector<Numbers> all;
        for (int64_t cut = 0; cut < 30; ++cut) {
            Limiter limiter(48000, 1);
            Numbers sound(8192, 0.0);
            sound[2000] = sound[2001] = value;
            std::vector<uint8_t> changed(sound.size());
            limiter.pass(sound.data(), 2001 + cut, nullptr, changed.data(), nullptr);
            for (int64_t at = 2001 + cut; at < 8192;) {
                const int64_t count = std::min<int64_t>(cut % 2 ? 5 : 4096, 8192 - at);
                limiter.pass(&sound[size_t(at)], count, nullptr, &changed[size_t(at)], nullptr);
                at += count;
            }
            CHECK(highestOf(sound) < value * 0.9);
            all.push_back(sound);
        }
        CHECK(std::all_of(all.begin(), all.end(), [&](const Numbers &one) { return one == all.front(); }));
    }
}

// The detector rests where it can see from the samples that nothing between them is too high. These four lie as far below full scale
// as it can be missed: every sample has the sign that raises the place in the middle.
TEST(a_height_that_no_sample_near_it_has_is_caught)
{
    Numbers sound(size_t(2 * kSecond), 0.0);
    constexpr size_t kAt = 60001;
    for (int k = 0; k < 12; ++k) {
        const double sign = k % 2 ? -1.0 : 1.0;
        sound[kAt - size_t(k)] = sign * 0.45, sound[kAt + 1 + size_t(k)] = sign * 0.45;
    }
    CHECK_SAME(highestOf(sound), 0.45);
    CHECK(heightOf(sound) > 1.05);
    const Limited got = limited(sound, 1, 48000);
    // Most of it lies where the filter falls already: it reads 1.0752 of the 1.25, and turns down by that.
    CHECK(got.changed[kAt] && heightOf(got.sound) < heightOf(sound) / 1.074);
    for (double &value : sound)
        value *= 0.92;
    CHECK(limited(sound, 1, 48000).sound == sound);
}

namespace {

// What comes out of a player whose device is ours alone, or is not, and whether it says that these are the file's own numbers.
struct Out {
    Numbers sound;
    bool pure;
};

template <typename Change>
Out played(const Sound &song, bool alone, const Format &format, const Change &change)
{
    Player player(format, alone);
    change(player);
    player.track(makeWav(song), 1, 0, measuredAs(-17.99, 0.9)); // a hundredth of a dB louder than all are to be
    player.send(Kind::Play);
    const auto bytes = player.run(song.frames() * int64_t(format.rate) / song.rate);
    const Out out { numbers(bytes, format.type), player.state().pure };
    player.clean();
    return out;
}

} // namespace

TEST(alone_with_a_device_a_loud_song_keeps_its_own_numbers_and_with_the_smallest_change_it_does_not_pass_full_scale)
{
    const Sound song = corners(2);
    const Numbers own = numbersOf(song);
    CHECK(highestOf(own) < 1.0 && heightOf(own, 2) > 1.41);
    const Format format = stream(SampleType::F32), other { 44100, 2, FrontLeft | FrontRight, SampleType::F32, 32, false };
    const auto nothing = [](Player &) {};
    const Out is = played(song, true, format, nothing);
    CHECK(is.sound == own && is.pure);
    CHECK(played(song, true, stream(SampleType::S16), nothing).sound == own);

    const auto wish = [](Wishing wishes) { return [wishes](Player &player) { player.sound(wishes); }; };
    Wishing more, curve, room;
    more.leveling = Leveling::Track;
    curve.equalizer.sliders = std::vector<double>(10, 0.0);
    curve.equalizer.sliders[2] = 0.1;
    room.room.balance = 0.01;
    // Not the last ones: a song that ends at full scale rings there, and what comes behind it is silence.
    const auto within = [&](const Out &out, const char *what) {
        const Case at(what);
        const double height = heightOf(Numbers(out.sound.begin() + 20000, out.sound.end() - 2000), 2);
        CHECK(!out.pure && height > 0.9);
        if (height > kReads)
            fail("between two samples", 0, shown(decibels(height), 4) + " dB beyond full scale");
    };
    within(played(song, false, format, nothing), "shared");
    within(played(song, true, format, wish(more)), "a hundredth of a dB");
    within(played(song, true, format, wish(curve)), "a slider");
    within(played(song, true, format, wish(room)), "the balance");
    within(played(song, true, format, [](Player &player) { player.volume(0.9999); }), "the volume");
    within(played(song, true, other, nothing), "another rate");
}

// In front of a song's first frame lies silence, and in front of the first one behind a jump as well. What the filter finds between
// the two is not the song's.
TEST(alone_with_a_device_a_song_that_begins_as_loud_as_it_goes_keeps_its_own_numbers_also_behind_a_jump)
{
    Sound song { 48000, 2, 16, {} };
    for (int64_t i = 0; i < 2 * kSecond; ++i) {
        const int64_t since = i % kSecond;
        const auto value = since < 12 ? (since % 2 ? -32767 : 32767) : int32_t(std::lround(9000.0 * std::sin(kTurn * double(i) / 100.0)));
        song.samples.insert(song.samples.end(), 2, value);
    }
    const Numbers own = numbersOf(song);
    Numbers begins(256, 0.0);
    for (int64_t i = 0; i < 1000; ++i)
        begins.push_back(own[size_t(i) * 2]);
    CHECK(limited(begins, 1, 48000).changed[255]); // or it would show nothing
    for (const int64_t from : { int64_t(0), kSecond }) {
        const Case at("from frame " + std::to_string(from));
        Player player(stream(SampleType::F32), true);
        player.track(makeWav(song), 1, from);
        player.send(Kind::Play);
        const Numbers got = numbers(player.run(kSecond / 2), SampleType::F32);
        CHECK_SAME(player.state().limited, uint64_t(0));
        const int64_t rises = from > 0 ? kSecond * 3 / 100 : 0; // the fade that every song has which goes on in its middle
        CHECK(std::equal(got.begin() + rises * 2, got.end(), own.begin() + (from + rises) * 2));
        player.clean();
    }
}

// The lowest rates that the core takes: there 5 ms are fewer frames than the filter between two samples needs.
TEST(a_loud_song_of_a_very_low_rate_is_turned_down_in_time_and_no_frame_of_it_is_missing)
{
    for (const uint32_t rate : { 1000u, 2205u }) {
        const Case at(std::to_string(rate) + " Hz");
        std::vector<float> loud; // up to its last frame
        for (int64_t i = 0; i < 3 * int64_t(rate); ++i)
            loud.push_back(float((i < rate ? 0.5 : 1.5) * std::sin(0.3 * double(i))));
        const Bytes song = floatWav(rate, 1, loud);
        Player player; // the output takes the song's own rate
        player.track(song, 1);
        player.send(Kind::Play);
        const Numbers got = numbers(player.run(4 * int64_t(rate)), SampleType::F32); // a second of silence behind it
        CHECK_SAME(player.output.format().rate, rate);
        CHECK(std::all_of(got.begin() + ptrdiff_t(loud.size()), got.end(), [](double value) { return value == 0.0; }));
        CHECK(highestOf(got) <= 1.0 && ended(player.state()) == std::vector<uint64_t> { 1 });
        double before = 1.0, steepest = 0.0;
        for (size_t i = 0; i < loud.size(); ++i) {
            if (std::abs(loud[i]) < 0.1f)
                continue;
            const double level = got[i] / double(loud[i]);
            CHECK(level > 0.6 && level <= 1.0);
            steepest = larger(steepest, std::abs(level - before));
            before = level;
        }
        note("the level moves by at most " + shown(steepest, 3) + " from frame to frame");
        CHECK(before < 0.7 && steepest < 0.1);
        player.clean();

        // Without a device, and behind another song that has one for itself, it is planned at its own rate; not so for a shared one.
        for (const char *way : { "no device", "alone", "shared" }) {
            const Case how(way);
            auto all = std::make_shared<World>();
            const bool isThere = std::string(way) != "no device", alone = std::string(way) == "alone";
            if (isThere) {
                all->units["a"].name = "Headphones";
                all->standard = "a";
            }
            DevicePlayer other(all);
            other.to("", alone);
            if (alone) {
                other.track(makeWav(makeLoud(48000, 2, 16, 4800)), 1);
                other.send(Kind::Play);
                other.run(5);
            }
            other.track(song, 2);
            other.send(Kind::Play);
            other.run(150);
            const State state = other.state();
            CHECK_SAME(state.track, uint64_t(2));
            CHECK_SAME(state.open, isThere);
            if (isThere) {
                CHECK(state.phase == State::Phase::Playing && state.limited > 0);
                const Numbers heard = heardFrom(other.unit("a"));
                CHECK(highestOf(heard) <= 1.0 && highestOf(heard) > 0.9);
            }
            other.clean();
        }
    }
}

TEST(alone_with_a_device_night_mode_and_a_crossfade_do_not_pass_full_scale_where_they_change_a_loud_song)
{
    // Eight seconds that are soft and eight that are as loud as it goes. Night Mode knows how high the song goes between its samples.
    Sound song = corners(16);
    for (size_t i = 0; i < song.samples.size() / 2; ++i)
        song.samples[i] = song.samples[i] * 2 / 5;
    const Bytes file = makeWav(song);
    MemoryReader reader(file);
    const std::atomic<bool> goOn { false };
    const auto found = measure(reader, 100, goOn);
    Player player(stream(SampleType::F32), true);
    Wishes night;
    night.night = true;
    player.sound(night);
    player.track(file, 1, 0, measuredAs(*found->loudness, found->peak), found->line);
    player.send(Kind::Play);
    player.run(12 * kSecond);
    const Numbers loud = numbers(player.run(3 * kSecond), SampleType::F32);
    CHECK(!player.state().pure);
    const double height = heightOf(loud, 2);
    note("a loud place is " + shown(decibels(highestOf(loud) * 32768.0 / 32767.0), 2) + " dB high at night");
    CHECK(highestOf(loud) < 0.999 && height > 0.9 && height <= kReads);
    player.clean();

    Player other(stream(SampleType::F32), true);
    other.sound({ Leveling::Off, 0.0, Join::Kind::Crossfade, 1.0 });
    other.track(makeWav(corners(3)), 1);
    other.next(makeWav(corners(3)), 2, 1);
    other.send(Kind::Play);
    const Numbers all = numbers(other.run(5 * kSecond), SampleType::F32), own = numbersOf(corners(5));
    const Numbers both(all.begin() + (2 * kSecond + 100) * 2, all.begin() + (3 * kSecond - 100) * 2);
    CHECK(heightOf(both, 2) > 0.9 && heightOf(both, 2) <= kReads);
    CHECK(std::equal(all.begin(), all.begin() + (2 * kSecond - 240) * 2, own.begin()));
    other.clean();
}

// What is mixed ahead for a device of our own must not be heard on one that others use, not for its first moment either, nor at
// a volume that is not full; and the other way round the song must be its own from its first frame on.
TEST(a_song_that_waits_is_mixed_anew_when_its_device_becomes_ours_or_does_not)
{
    const Sound song = corners(2);
    const Numbers own = numbersOf(song);
    const auto computer = [] {
        auto all = std::make_shared<World>();
        all->units["a"].name = "Headphones";
        all->standard = "a";
        return all;
    };
    struct Way {
        const char *what;
        Answer alone;       // what the device says to that wish
        bool first, second; // the wish while it waits, and the last one
        double volume;
        bool isOwn;
    };
    const Way ways[] = { { "another program has it", Answer::Busy, true, false, 1.0, false },
                         { "the user wants it shared after all", Answer::Done, true, false, 1.0, false },
                         { "the volume is lowered", Answer::Done, true, true, 0.9999, false },
                         { "the user wants it alone after all", Answer::Done, false, true, 1.0, true } };
    for (const Way &way : ways)
        for (const bool begins : { true, false }) { // the song has not begun yet, or it stands and its device was let go
            const Case at(std::string(way.what) + (begins ? "" : ", later"));
            if (!begins && way.alone != Answer::Done)
                continue;
            DevicePlayer player(computer());
            Unit &unit = player.unit("a");
            unit.alone = way.alone;
            player.to("", way.first);
            player.track(makeWav(song), 1);
            if (!begins || way.alone != Answer::Done)
                player.send(Kind::Play);
            player.run(20);
            if (!begins) {
                player.send(Kind::Pause);
                player.run(400);
            }
            CHECK(!player.state().open);
            const Segment from = begins ? Segment {} : player.state().where(player.state().clock.until);
            player.to("", way.second);
            player.volume(way.volume);
            player.send(Kind::Play);
            player.run(40);
            const State state = player.state();
            CHECK(state.phase == State::Phase::Playing && state.output.alone == way.second && state.pure == way.isOwn);
            // Not the fade that every song has which goes on in its middle.
            const int64_t skipped = begins ? 0 : kSecond * 3 / 100;
            const Numbers got = heardFrom(unit), heard(got.begin() + skipped * 2, got.begin() + kSecond / 4 * 2);
            if (way.isOwn)
                CHECK(std::equal(heard.begin(), heard.end(), own.begin() + (from.frame + skipped) * 2));
            else if (const double height = heightOf(heard, 2); !(height > 0.9 && height <= kReads))
                fail("between two samples", 0, shown(decibels(height), 4) + " dB beyond full scale");
            player.clean();
        }
}

TEST(what_is_changed_while_a_loud_song_plays_alone_with_a_device_does_not_click)
{
    const Sound song = corners(6);
    const Numbers own = numbersOf(song);
    Player player(stream(SampleType::F32), true);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    Numbers got = numbers(player.run(kSecond), SampleType::F32);
    CHECK(player.state().pure);
    const auto more = [&](int64_t frames) {
        const Numbers next = numbers(player.run(frames), SampleType::F32);
        got.insert(got.end(), next.begin(), next.end());
    };
    player.volume(0.9999);
    more(kSecond);
    CHECK(!player.state().pure);
    const Numbers turned(got.end() - kSecond / 2, got.end());
    CHECK(heightOf(turned, 2) < kReads);
    player.volume(1.0);
    more(2 * kSecond);
    CHECK(player.state().pure);
    CHECK(std::equal(got.end() - kSecond, got.end(), own.begin() + ptrdiff_t(got.size()) - kSecond));
    double steepest = 0.0;
    for (size_t i = 2; i < got.size(); ++i)
        steepest = larger(steepest, std::abs(got[i] / own[i] - got[i - 2] / own[i - 2]));
    note("the level moves by at most " + shown(steepest * 1e4, 2) + " ten-thousandths from frame to frame");
    // Over the 30 ms of every change it goes from the song's own level to the one that brings the highest place to full scale, and the
    // volume by its ten-thousandth.
    CHECK(steepest <= (1.0 - 1.0 / (heightOf(Numbers(own.begin(), own.begin() + kSecond), 2) * kReads)) / 1440.0 + 0.0001);
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
}

TEST(soon_after_a_single_peak_the_sound_is_its_own_again)
{
    // One sample too high, then three seconds of a tone that goes nearer to full scale than the place to which the limiter
    // turns down what passes it. They die away: a sound that is cut off rings.
    Numbers noise { 1.5, 1.5 };
    for (int64_t i = 0; i < 3 * kSecond; ++i) {
        const double value = (1.0 - 0x1p-14) * std::cos(kTurn * double(i) / 100.0) * std::min(double(3 * kSecond - i) / 4800.0, 1.0);
        noise.push_back(value);
        noise.push_back(-value);
    }
    const Limited after = limited(noise, 2, 48000);
    CHECK(after.changed.front() && after.changed[200]);
    size_t last = 0;
    for (size_t i = 0; i < after.changed.size(); ++i)
        last = after.changed[i] ? i : last;
    note("the limiter is out of the way " + shown(double(last) / 48.0, 0) + " ms after a single peak 3.5 dB above full scale");
    CHECK(last < size_t(2 * kSecond));
    CHECK(std::equal(noise.begin() + ptrdiff_t(last + 1) * 2, noise.end(), after.sound.begin() + ptrdiff_t(last + 1) * 2));
}

TEST(the_level_goes_down_before_a_peak_without_a_step_and_comes_back)
{
    // A steady value shows the level itself. One sample is twice as high, much later two seconds of it are.
    const Numbers steady(size_t(8 * kSecond), 0.9);
    Numbers sound = steady;
    sound[size_t(kSecond)] = 1.8;
    std::fill_n(sound.begin() + 3 * kSecond, 2 * kSecond, 1.8);
    const Numbers got = limited(sound, 1, 48000).sound;
    Numbers level;
    for (size_t i = 0; i < got.size(); ++i)
        level.push_back(got[i] / sound[i]);
    const int64_t ahead = Limiter(48000, 1).ahead();
    CHECK_SAME(level[size_t(kSecond - ahead - 1)], 1.0);
    CHECK(got[size_t(kSecond)] <= 1.0 && got[size_t(kSecond)] > 0.999);
    double steepest = 0;
    for (size_t i = 1; i < level.size(); ++i)
        steepest = larger(steepest, std::abs(level[i] - level[i - 1]));
    const double deepest = *std::min_element(level.begin(), level.end()); // the edge of the two seconds goes higher than they do
    CHECK(steepest < (1.0 - deepest) * 2.1 / double(ahead - 12)); // over all of the time it has once it knows, and gently at both ends
    const auto behind = [&level](int64_t place, double seconds) { return level[size_t(place) + size_t(seconds * double(kSecond))]; };
    const double single = behind(kSecond, 0.15), longer = behind(5 * kSecond, 0.15);
    note("a tenth and a half of a second behind a peak of 5 dB the level is " + shown(decibels(single)) + " dB, behind two seconds of it "
         + shown(decibels(longer)) + " dB");
    CHECK(decibels(single) > -0.5);
    CHECK(decibels(longer) < -1.0); // otherwise it would go up and down with every beat
    CHECK_SAME(behind(kSecond, 1.9), 1.0);
    CHECK_SAME(behind(5 * kSecond, 2.9), 1.0);
}

TEST(a_tone_that_is_too_loud_stays_a_tone)
{
    std::string told;
    double worst = -200, cut = 0;
    for (const double frequency : { 50.0, 100.0, 1000.0, 5000.0 }) {
        Numbers sound = tone(frequency, 48000, 4 * kSecond);
        for (double &value : sound)
            value *= 1.41; // 3 dB too much: two songs in the middle of a crossfade
        const double added = addedToTone(limited(sound, 1, 48000).sound, size_t(2 * kSecond), frequency, 48000, 20.0);
        for (double &value : sound)
            value = std::clamp(value, -1.0, 1.0);
        cut = addedToTone(sound, size_t(2 * kSecond), frequency, 48000, 20.0);
        told += (told.empty() ? "" : ", ") + shown(frequency, 0) + " Hz " + shown(added) + " dB (cut off " + shown(cut) + ")";
        worst = larger(worst, added);
        CHECK(added < cut - 15.0);
    }
    note("what the limiter adds to a tone 3 dB above full scale: " + told);
    CHECK(worst < -30.0);
}

TEST(just_behind_a_height_between_two_samples_the_limiter_goes_on_as_if_it_had_never_stopped)
{
    // One height that no sample shows. Behind it the limiter has begun once more, at each place where that height is still one
    // of those by which it turns down.
    constexpr int64_t kAt = kSecond / 2;
    Numbers sound;
    for (int64_t i = 0; i < kSecond; ++i) {
        const int64_t far = i > kAt ? i - kAt - 1 : kAt - i;
        sound.push_back(0.3 * std::cos(kTurn * double(i) / 480.0) + (far < 12 ? (far % 2 ? -0.45 : 0.45) : 0.0));
    }
    CHECK(highestOf(sound) < 0.8 && heightOf(sound) > 1.2);
    const auto pass = [&sound](Limiter &limiter, int64_t from, int64_t until, Limiter::Levels *after) {
        Numbers out(sound.begin() + from, sound.begin() + until);
        std::vector<uint8_t> changed(out.size());
        for (int64_t done = 0; done < until - from;) {
            const int64_t count = std::min(Limiter::kMostFed, until - from - done);
            limiter.pass(out.data() + done, count, nullptr, changed.data() + done, after ? after + done : nullptr);
            done += count;
        }
        return out;
    };
    Limiter always(48000, 1), again(48000, 1);
    std::vector<Limiter::Levels> levels(sound.size());
    const Numbers whole = pass(always, 0, kSecond, levels.data());
    const int64_t ahead = always.ahead();
    for (int64_t place = kAt; place < kAt + ahead + 4; ++place) {
        const Case at("from " + std::to_string(place - kAt) + " frames behind it");
        again.begin();
        pass(again, place - again.remembers(), place, nullptr);
        again.resume(levels[size_t(place - 1)]);
        const Numbers got = pass(again, place, kSecond, nullptr);
        CHECK(std::equal(got.begin() + ahead, got.end(), whole.begin() + place + ahead));
    }
}

TEST(a_step_back_gives_the_same_numbers_again)
{
    // Three seconds that swell far above full scale. From any place not further back than the mixer may be ahead, they come
    // out as before, to the last bit, also with another row of tracks.
    std::vector<float> samples;
    Random random(6);
    for (int64_t i = 0; i < 3 * kSecond; ++i)
        for (int c = 0; c < 2; ++c)
            samples.push_back(float((2.0 * random.unit() - 1.0) * (1.0 + 0.9 * std::sin(double(i) * 0.0004))));
    const Bytes song = floatWav(48000, 2, samples);
    Bell mixer, control;
    const auto deckOf = [&](uint64_t id) {
        const auto open = [song](const std::atomic<bool> &, Reason &) { return std::make_unique<MemoryReader>(song); };
        auto deck = std::make_shared<Deck>(std::make_shared<Song>(id, open), 0, mixer, control);
        while (!deck->ready())
            std::this_thread::yield();
        return deck;
    };
    const auto first = deckOf(1), second = deckOf(2);
    const Format format = first->format();
    const auto cue = [&format](const std::shared_ptr<Deck> &deck, Join join) {
        return Cue { deck, nullptr, SpeakerMap(format, format), 1.0, join };
    };
    constexpr int64_t kAhead = kSecond / 2;
    Finish finish(format, kAhead);
    const auto mixOn = [&](int64_t most, bool names) {
        Numbers all;
        for (int64_t left = most; left > 0 && !finish.over();) {
            const int64_t wanted = std::min<int64_t>(left, 1 + random.below(4000));
            const size_t had = all.size();
            all.resize(had + size_t(wanted) * 2);
            std::vector<uint8_t> depths(size_t(wanted), 0);
            std::vector<float> seen(size_t(wanted) * 2);
            const Finish::Piece piece = finish.mix(all.data() + had, depths.data(), seen.data(), wanted);
            all.resize(had + size_t(piece.frames) * 2);
            if (piece.frames == 0)
                std::this_thread::yield();
            else if (names)
                CHECK(piece.name.track == 1 && piece.name.frame == piece.place);
            CHECK_SAME(std::count(depths.begin(), depths.begin() + ptrdiff_t(piece.frames), kAltered), ptrdiff_t(piece.limited));
            left -= piece.frames;
        }
        return all;
    };
    finish.begin({ cue(first, {}) }, 0);
    const Numbers whole = mixOn(INT64_MAX, true);
    CHECK_SAME(whole.size(), samples.size());
    CHECK(highestOf(whole) <= 1.0 && highestOf(whole) > 0.7);
    for (int i = 0; i < 40; ++i) {
        const int64_t reached = 1 + random.below(3 * kSecond), place = std::max<int64_t>(reached - random.below(kAhead), 0);
        const Case at("round " + std::to_string(i) + ", from " + std::to_string(reached) + " back to " + std::to_string(place));
        finish.begin({ cue(first, {}) }, 0);
        mixOn(reached, true);
        if (i % 2) // a track that follows, which touches nothing before the end
            finish.change({ cue(first, {}), cue(second, { Join::Kind::Gapless, 0.0 }) });
        finish.back(place);
        const Numbers got = mixOn(3 * kSecond - place - Limiter(48000, 2).ahead(), true);
        if (!std::equal(got.begin(), got.end(), whole.begin() + ptrdiff_t(place) * 2))
            fail("after a step back", 0, "the numbers are others");
    }
}

// On a device that is ours alone, where each of them has its own numbers before and behind.
TEST(two_songs_at_full_scale_are_laid_over_each_other_within_it)
{
    const Sound first = full(4), second = full(5, 9);
    const Numbers one = numbersOf(first), two = numbersOf(second);
    constexpr int64_t kOver = 2 * kSecond, kFrom = 4 * kSecond - kOver, kBefore = kFrom - kSecond / 10;
    Numbers both = one;
    both.resize(size_t(kFrom + 5 * kSecond) * 2, 0.0);
    for (int64_t i = 0; i < 5 * kSecond; ++i) {
        const double share = kTurn / 4.0 * double(std::min(i, kOver)) / double(kOver);
        for (size_t c = 0; c < 2; ++c) {
            double &value = both[size_t(kFrom + i) * 2 + c];
            value = (i < kOver ? value * std::cos(share) : 0.0) + two[size_t(i) * 2 + c] * std::sin(share);
        }
    }
    CHECK(highestOf(one) > 0.99 && highestOf(both) > 1.3);
    const double height = heightOf(Numbers(both.begin() + kFrom * 2, both.begin() + (kFrom + kOver) * 2), 2);
    Player player(stream(SampleType::F32), true);
    player.sound({ Leveling::Off, 0.0, Join::Kind::Crossfade, 2.0 });
    player.track(makeWav(first), 1);
    player.next(makeWav(second), 2, 1);
    player.send(Kind::Play);
    Numbers got = numbers(player.run(kBefore), SampleType::F32);
    CHECK(player.state().pure);
    Numbers more = numbers(player.run(kFrom + kOver - kBefore), SampleType::F32);
    CHECK(!player.state().pure);
    const uint64_t limitedFrames = player.state().limited;
    CHECK(limitedFrames > uint64_t(kSecond / 2) && limitedFrames <= uint64_t(kOver + kSecond));
    const Segment begins = player.begins(2);
    CHECK_SAME(begins.sound - begins.frame, kFrom); // looking ahead moves nothing
    got.insert(got.end(), more.begin(), more.end());
    more = numbers(player.run(3 * kSecond), SampleType::F32);
    got.insert(got.end(), more.begin(), more.end());
    CHECK(highestOf(got) <= 1.0);
    CHECK(std::equal(got.begin(), got.begin() + (kFrom - Limiter(48000, 2).ahead()) * 2, one.begin()));
    size_t last = 0;
    for (size_t i = 0; i < got.size(); ++i) {
        const double level = std::abs(both[i]) > 0.01 ? got[i] / both[i] : 1.0;
        CHECK(level > 0.99 / height && level < 1.0 + 1e-5); // what the one limiter must do, and nothing else
        last = got[i] != both[i] ? i / 2 : last;
    }
    CHECK(int64_t(last) < kFrom + kOver + 3 * kSecond / 2); // the rest of the second song is its own again
    CHECK(player.state().pure);
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
}

TEST(no_song_is_cut_off_at_the_output)
{
    // A song in floats that goes 4 dB beyond full scale, as loud MP3 files do, and one at another rate: between the samples of
    // a song that ends at full scale the sound itself goes higher.
    std::vector<float> samples;
    Random random(4);
    for (int64_t i = 0; i < 2 * kSecond; ++i)
        samples.push_back(float(3.2 * random.unit() - 1.6));
    Sound steps { 44100, 1, 16, {} };
    for (int64_t i = 0; i < 2 * 44100; ++i)
        steps.samples.push_back((i / 11) % 2 ? 32767 : -32768);
    for (const auto &[name, song] : { std::pair { "too loud", floatWav(48000, 1, samples) }, std::pair { "at another rate", makeWav(steps) } })
        for (const SampleType type : { SampleType::F32, SampleType::S16 }) {
            const Case at(std::string(name) + (type == SampleType::S16 ? ", 16 bit" : ", floats"));
            Player player(stream(type, 1));
            player.track(song, 1);
            player.send(Kind::Play);
            const Numbers got = numbers(player.run(2 * kSecond), type);
            const double most = highestOf(got);
            CHECK(heightOf(got) > 0.97);
            CHECK(most <= (type == SampleType::S16 ? 32766.0 / 32768.0 : 1.0)); // below the last step nothing can have been cut
            CHECK(player.state().limited > uint64_t(kSecond / 2));
            player.clean();
        }
}
