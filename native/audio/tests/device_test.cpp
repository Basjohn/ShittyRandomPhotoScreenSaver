// Playing on devices, without one: the decisions on their own, and the whole engine on devices that are only pretended and
// do everything a real one does wrong. No device of this computer is asked for anything.
#include <array>
#include <chrono>
#include <limits>

#include "../src/device/choose.h"
#include "../src/device/device_clock.h"
#include "../src/device/naming.h"
#include "pretended.h"
#include "ring_view.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000, kFade = 1440;
constexpr double kClose = 1e-6; // of full scale: more than rounding and dither in 24 bits or 32 bit floats

using Numbers = std::vector<double>;
using Phase = State::Phase;
using Next = Output::Step;

std::shared_ptr<World> computer()
{
    auto all = std::make_shared<World>();
    all->units["a"].name = "Headphones";
    all->units["b"].name = "Loudspeakers";
    all->standard = "a";
    return all;
}

Numbers numbersOf(const Sound &sound)
{
    Numbers all;
    for (const int32_t sample : sound.samples)
        all.push_back(double(sample) / std::ldexp(1.0, int(sound.bits) - 1));
    return all;
}

// `got`, from its frame `at` on, is the song from `frame` on, times a level that runs in a straight line.
void checkSong(const Numbers &got, int64_t at, const Numbers &song, int64_t frame, int64_t count, const char *what,
               double from = 1.0, double to = 1.0, size_t channels = 2)
{
    if (at < 0 || frame < 0 || size_t(at + count) * channels > got.size() || size_t(frame + count) * channels > song.size())
        fail(what, 0, "is too short: " + std::to_string(got.size() / channels) + " frames");
    for (int64_t i = 0; i < count; ++i)
        for (size_t c = 0; c < channels; ++c) {
            const double level = from + (to - from) * double(i) / double(count);
            const double is = got[size_t(at + i) * channels + c], wanted = song[size_t(frame + i) * channels + c] * level;
            if (from == to ? is != wanted : !(std::abs(is - wanted) <= kClose))
                fail(what, 0, "differs at frame " + std::to_string(i) + " of " + std::to_string(count));
        }
}

void checkSilent(const Numbers &got, int64_t at, const char *what, size_t channels = 2)
{
    for (size_t i = size_t(at) * channels; i < got.size(); ++i)
        if (got[i] != 0.0)
            fail(what, 0, "is not silent at frame " + std::to_string(i / channels));
}

// Whether the output has failed, and says why.
bool failedWithReason(const State &state)
{
    return !state.results.empty() && state.results.back().kind == Result::Kind::OutputFailed
        && state.results.back().reason.fault == Fault::Device && !state.results.back().reason.text.empty();
}

const Format kSong { 48000, 2, 3, SampleType::S16, 16, false };

} // namespace

TEST(a_device_used_alone_gets_the_best_it_takes)
{
    // Devices that take a part of all rates, speakers and ways to store a number, by chance. Whatever they are, the song's
    // own speakers come before its rate, its rate before another, and every bit is kept where any way they take keeps it.
    Random random(12);
    const uint32_t songRates[] = { 22050, 44100, 48000, 88200, 96000, 192000 };
    const uint32_t rates[] = { 44100, 48000, 88200, 96000, 176400, 192000 };
    for (int turn = 0; turn < 3000; ++turn) {
        const auto chance = [&random](int part) { return random.below(part) == 0; };
        const bool alone = chance(2), sides = chance(2), six = chance(2), three = chance(2), four = chance(2), whole = chance(2),
                   two = chance(2);
        std::vector<uint32_t> taken;
        for (const uint32_t rate : rates)
            if (chance(2))
                taken.push_back(rate);
        const auto takes = [&](const Setup &one) {
            const Format &format = one.format;
            const bool rate = std::find(taken.begin(), taken.end(), format.rate) != taken.end();
            const bool speakers = format.channels == 2 || (format.channels == 1 && alone)
                || (format.channels == 6 && six && format.layout == (sides ? 0x60Fu : 0x3Fu));
            const bool store = format.type == SampleType::S16 ? two
                : format.type != SampleType::S32              ? false
                : one.packed                                  ? three
                : format.bits == 24                           ? four
                                                              : whole;
            return rate && speakers && store && one.alone && one.device == "a";
        };
        Format song = kSong;
        song.rate = songRates[random.below(6)];
        song.channels = std::array { 1u, 2u, 6u }[size_t(random.below(3))];
        song.layout = usualLayout(song.channels);
        song.bits = chance(2) ? 16 : 24;
        song.type = song.bits == 16 ? SampleType::S16 : SampleType::S32;
        Setup picked;
        const Answer answer = pick(offers("a", song, Unit().mix),
                                   [&takes](const Setup &one) { return takes(one) ? Answer::Done : Answer::Unfit; }, picked);
        const Case at("turn " + std::to_string(turn));
        if (taken.empty() || !(two || three || four || whole)) {
            CHECK(answer == Answer::Unfit);
            continue;
        }
        CHECK(answer == Answer::Done && takes(picked));
        CHECK_SAME(picked.format.channels, song.channels == 6 && six ? 6u : 2u);
        if (std::find(taken.begin(), taken.end(), song.rate) != taken.end())
            CHECK_SAME(picked.format.rate, song.rate);
        else if (std::any_of(taken.begin(), taken.end(), [&song](uint32_t rate) { return rate > song.rate; }))
            CHECK(picked.format.rate > song.rate);
        CHECK(picked.format.bits >= 24 || !(three || four || whole)); // also for 16 bits: the volume needs the room
    }
    // One that says it is not to be had at all is not asked for the other forms.
    int asked = 0;
    Setup none;
    CHECK(pick(offers("a", kSong, Unit().mix), [&asked](const Setup &) { return ++asked, Answer::Barred; }, none) == Answer::Barred);
    CHECK_SAME(asked, 1);
}

TEST(what_happens_to_the_devices_decides_what_the_sound_does)
{
    // The table of the design page, "Device changes".
    const Route anywhere {}, headphones { "a", false }, alone { "", true };
    struct Row {
        const char *what;
        Situation now;
        Next wanted;
        bool bared = false, remixed = false;
    };
    const Row rows[] = {
        { "nothing", { anywhere, "a", false, true, "a", Answer::Done }, Next::Stay },
        { "another standard", { anywhere, "a", false, true, "b", Answer::Done }, Next::Again },
        { "another standard, a named device", { headphones, "a", false, true, "b", Answer::Done }, Next::Stay },
        { "no standard any more", { anywhere, "a", false, true, "", Answer::Done }, Next::Stay },
        { "unplugged", { anywhere, "a", false, false, "a", Answer::Changed }, Next::Pause },
        { "unplugged, and the system names another", { anywhere, "a", false, false, "b", Answer::Changed }, Next::Pause },
        { "unplugged, the stream does not know it yet", { anywhere, "a", false, false, "b", Answer::Done }, Next::Pause },
        { "the stream says that it is gone", { anywhere, "a", false, true, "b", Answer::Gone }, Next::Pause },
        { "a named one unplugged", { headphones, "a", false, false, "b", Answer::Changed }, Next::Pause },
        { "another format", { headphones, "a", false, true, "b", Answer::Changed }, Next::Again },
        { "it takes no more", { anywhere, "a", false, true, "a", Answer::Late }, Next::Again },
        { "somebody else took it for himself", { anywhere, "a", false, true, "a", Answer::Busy }, Next::Pause },
        { "the user names another", { headphones, "b", false, true, "b", Answer::Done }, Next::Again },
        { "the user names another, this one is gone", { headphones, "b", false, false, "b", Answer::Changed }, Next::Again },
        { "the user wants it alone", { alone, "a", false, true, "a", Answer::Done }, Next::Again },
        { "alone, and another standard", { alone, "a", true, true, "b", Answer::Done }, Next::Again },
        { "what was agreed is over", { headphones, "b", false, true, "b", Answer::Over }, Next::Pause },
        { "headphones pulled out of it", { headphones, "a", false, true, "a", Answer::Done }, Next::Pause, true },
        { "headphones pulled out, the stream is over too", { anywhere, "a", false, true, "b", Answer::Changed }, Next::Pause, true },
        { "the user wants it past the system's effects, or not any more", { headphones, "a", false, true, "a", Answer::Done },
          Next::Again, false, true },
        { "and just then the headphones are pulled out", { headphones, "a", false, true, "a", Answer::Done }, Next::Pause, true, true },
        { "another mix, and the stream goes on", { anywhere, "a", false, true, "a", Answer::Done }, Next::Again, false, true },
    };
    for (const Row &row : rows) {
        const Case at(row.what);
        Situation now = row.now;
        now.bared = row.bared;
        now.remixed = row.remixed;
        CHECK(decide(now) == row.wanted);
    }
    for (const Answer answer : { Answer::Late, Answer::Busy, Answer::Barred, Answer::Unfit, Answer::Changed, Answer::Gone,
                                 Answer::Over, Answer::Off, Answer::Failed })
        CHECK(told(answer, false).failed() && !told(answer, false).text.empty());
    CHECK(stays(Answer::Done, false).empty());
    CHECK(!stays(Answer::Done, true).empty() && !stays(Answer::Unfit, false).empty() && !stays(Answer::Barred, false).empty());
    CHECK(stays(Answer::Unfit, false) != stays(Answer::Barred, false) && stays(Answer::Unfit, false) != stays(Answer::Done, true));
}

TEST(a_devices_reports_become_an_even_clock)
{
    constexpr double rate = 48000.0;
    double furthest = 0;
    for (const double fast : { 0.0, 0.0002, -0.0002, 0.001 }) {
        const Case at("faster by " + std::to_string(fast));
        Random random(9);
        DeviceClock clock;
        clock.begin(48000);
        const auto line = [&clock](int64_t time) {
            const Moment moment = clock.moment();
            return double(moment.frame) + double(time - moment.time) * 1e-9 * moment.pace;
        };
        CHECK(line(5000000000) < 0.0); // nothing is heard yet
        double place = 0, last = -1;
        int64_t now = 7000000000;
        double worst = 0, paces = 0;
        for (int i = 0; i < 6000; ++i) {
            const bool stands = i >= 3000 && i < 3010, jumps = i == 4500; // a tenth of a second without sound, and a leap
            now += 10000000;
            if (!stands)
                place += rate * 0.01 * (1.0 + fast) + (jumps ? rate / 10 : 0.0);
            CHECK(line(now) >= last - 1e-3); // never backwards, not even before the next report
            const int64_t asked = now - random.below(4000000); // it was true up to four milliseconds ago
            clock.report({ std::llround(place - double(now - asked) * 1e-9 * rate + (random.unit() - 0.5) * 0.003 * rate), asked }, now);
            const double is = line(now);
            CHECK(is >= last - 1e-3);
            last = is;
            const int since = i % 1500; // half a minute, then something has happened
            if (since >= 1000) {
                worst = std::max(worst, std::abs(is - place));
                paces += clock.moment().pace / rate / 2000.0;
            }
        }
        CHECK(worst < 0.001 * rate); // a thousandth of a second
        CHECK(std::abs(paces - 1.0 - fast) < 0.0001);
        furthest = std::max(furthest, worst);
    }
    note("reports that jitter by 3 ms, a device up to 0.1 % fast: the clock stays within " + std::to_string(furthest / rate * 1000)
         + " ms of the ear");
}

TEST(a_shared_device_gets_every_song_in_the_systems_own_format)
{
    const Sound first = makeLoud(48000, 2, 16, 3 * kSecond), second = makeLoud(44100, 1, 24, 88200, 4);
    DevicePlayer player(computer());
    player.track(makeWav(first), 1);
    player.send(Kind::Play);
    player.run(100);
    const Unit &a = player.unit("a");
    const Numbers got = heardFrom(a);
    CHECK_SAME(int64_t(got.size()), 2 * kSecond);
    checkSong(got, 0, numbersOf(first), 0, kSecond, "the song");
    State state = player.state();
    CHECK(state.pure && state.open);
    CHECK(state.given == a.mix && a.setup.format == a.mix && !a.setup.alone);
    CHECK_SAME(state.output.device, std::string("a"));
    CHECK_SAME(state.output.name, std::string("Headphones"));
    CHECK(state.output.ready && !state.output.alone && !state.output.trouble.failed());
    CHECK(state.output.delay > 30000000 && state.output.delay < 60000000); // its buffer and the way to the ear

    player.track(makeWav(second), 2);
    player.run(100);
    state = player.state();
    CHECK(state.phase == Phase::Playing && state.track == 2 && !state.pure);
    CHECK(state.format.rate == 44100 && state.given == a.mix);
    player.run(150);
    CHECK(player.state().phase == Phase::Ended);
    CHECK_SAME(a.opened, 1u);
    CHECK_SAME(a.dry, int64_t(0));
    CHECK_SAME(player.unit("b").asked, 0);
    CHECK_SAME(player.state().output.gaps, uint64_t(0));
    player.clean();
}

TEST(a_device_used_alone_gets_every_number)
{
    struct Row {
        const char *what;
        std::function<bool(const Setup &)> takes;
        uint32_t rate, channels, bits, given;
        bool pure;
    };
    const auto stored = [](SampleType type, uint32_t bits, bool packed = false) {
        return [type, bits, packed](const Setup &one) {
            return one.format.type == type && one.format.bits == bits && one.packed == packed && one.format.channels == 2;
        };
    };
    const Row rows[] = {
        { "it takes everything", [](const Setup &) { return true; }, 44100, 2, 16, 44100, true },
        { "16 bits only", stored(SampleType::S16, 16), 44100, 2, 16, 44100, true },
        { "16 bits only, for 24", stored(SampleType::S16, 16), 44100, 2, 24, 44100, false },
        { "24 bits in three bytes", stored(SampleType::S32, 24, true), 96000, 2, 24, 96000, true },
        { "24 bits in four", stored(SampleType::S32, 24), 48000, 2, 16, 48000, true },
        { "32 bits only", stored(SampleType::S32, 32), 192000, 2, 24, 192000, true },
        { "floats only", stored(SampleType::F32, 32), 48000, 2, 24, 48000, true },
        { "two channels only", stored(SampleType::S32, 24), 44100, 1, 16, 44100, true },
        { "speakers at the sides", [](const Setup &one) { return one.format.layout == 0x60F; }, 48000, 6, 24, 48000, true },
        { "no 44.1 kHz", [](const Setup &one) { return one.format.rate != 44100; }, 44100, 2, 16, 88200, false },
        { "48 kHz only", [](const Setup &one) { return one.format.rate == 48000; }, 44100, 2, 16, 48000, false },
    };
    for (const Row &row : rows) {
        const Case at(row.what);
        const Sound song = makeLoud(row.rate, row.channels, row.bits, row.rate * 2);
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        a.takes = row.takes;
        player.to("", true);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(100);
        const State state = player.state();
        CHECK(state.phase == Phase::Playing && state.output.alone && a.setup.alone);
        CHECK_SAME(state.given.rate, row.given);
        CHECK_SAME(state.format.rate, row.rate);
        CHECK_SAME(state.pure, row.pure);
        CHECK_SAME(a.opened, 1u);
        const Numbers got = heardFrom(a), whole = numbersOf(song);
        const size_t channels = a.setup.format.channels;
        CHECK_SAME(got.size(), size_t(row.given) * channels);
        for (size_t i = 0; row.pure && i < got.size(); ++i)
            if (got[i] != whole[row.channels == 1 ? i / channels : i])
                fail("the song", 0, "differs at frame " + std::to_string(i / channels));
        CHECK(std::abs(player.place() - int64_t(row.rate) * (int64_t(row.given) - a.latency) / row.given) <= 2);
        player.clean();
    }
}

TEST(a_device_that_cannot_be_had_alone_is_never_used_with_others)
{
    Sound song = makeLoud(48000, 2, 16, 2 * kSecond);
    for (int32_t &sample : song.samples)
        sample /= 2; // within full scale between the samples too: else a shared device gets other numbers
    for (const Answer answer : { Answer::Busy, Answer::Barred, Answer::Unfit }) {
        const Case at("answer " + std::to_string(int(answer)));
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        a.alone = answer == Answer::Unfit ? Answer::Done : answer;
        a.takes = [answer](const Setup &) { return answer != Answer::Unfit; };
        player.to("", true);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(20);
        State state = player.state();
        CHECK(state.phase == Phase::Paused && !state.open);
        CHECK(failedWithReason(state) && state.output.trouble.failed());
        CHECK_SAME(a.opened + player.unit("b").opened, 0u);

        player.to(""); // the user's own decision
        player.send(Kind::Play);
        player.run(50);
        checkSong(heardFrom(a), 0, numbersOf(song), 0, kSecond / 2, "shared after all");
        state = player.state();
        CHECK(state.phase == Phase::Playing && !state.output.alone && !state.output.trouble.failed());
        player.clean();
    }
}

TEST(a_song_whose_sound_is_changed_in_the_moment_it_begins_does_not_begin_twice)
{
    // The new treatment is so much work that the device could have had the old beginning long before.
    const Format wide { 192000, 8, usualLayout(8), SampleType::F32, 32, false };
    DevicePlayer player(computer());
    player.unit("a").mix = wide;
    player.track(makeWav(makeLoud(wide.rate, wide.channels, 16, wide.rate)), 1);
    player.settle();
    Wishes wishes;
    wishes.equalizer.sliders = std::vector<double>(31, 3.0);
    player.sound(wishes);
    player.send(Kind::Play);
    player.run(30);
    const State state = player.state();
    CHECK(state.phase == Phase::Playing && state.equalized && !state.segments.empty());
    for (const Segment &one : state.segments)
        CHECK_SAME(one.sound, one.frame);
    player.clean();
}

TEST(what_a_device_really_takes_is_asked_once)
{
    // While it plays, a device is asked nothing. So a song it does not take as it is ends the stream once; from then on it is
    // known how such songs go there, and the next one follows without an opening.
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    a.takes = [](const Setup &one) { return one.format.rate == 44100; };
    player.to("", true);
    player.track(makeWav(makeLoud(44100, 2, 16, 4 * 44100)), 1);
    player.send(Kind::Play);
    player.run(50);
    player.track(makeWav(makeLoud(48000, 2, 16, 4 * kSecond)), 2);
    player.run(50);
    CHECK_SAME(player.state().given.rate, 44100u);
    const uint32_t opened = a.opened;
    CHECK(opened <= 2);
    const int asked = a.asked;
    player.track(makeWav(makeLoud(48000, 2, 16, 4 * kSecond, 5)), 3);
    player.run(50);
    CHECK_SAME(a.opened, opened);
    CHECK(a.asked < asked + 10);
    CHECK(player.state().phase == Phase::Playing && player.state().track == 3);
    player.clean();
}

TEST(the_place_that_is_told_is_the_one_at_the_ear)
{
    const Sound song = makeLoud(48000, 2, 16, 12 * kSecond);
    double furthest = 0;
    for (const double fast : { 0.0003, -0.0003 })
        for (const bool alone : { false, true })
            for (const int says : { 100, 10, 0 }) {
                const Case at(std::string(alone ? "alone" : "shared") + ", it says its place " + std::to_string(says) + " times a second");
                const bool silent = says == 0;
                DevicePlayer player(computer());
                Unit &a = player.unit("a");
                a.fast = fast;
                a.jitter = says == 10 ? 0.0005 : 0.002;
                a.rare = says == 10 ? 0.1 : 0.0;
                a.latency = 1200;
                a.silent = silent;
                player.to("", alone);
                player.track(makeWav(song), 1);
                player.send(Kind::Play);
                int64_t last = 0;
                for (int i = 0; i < 900; ++i) {
                    player.run(1);
                    const int64_t place = player.place();
                    CHECK(place >= last);
                    last = place;
                    // One that says nothing plays, as far as anyone can know, what has left its buffer.
                    if (i > 500)
                        furthest = std::max(furthest, std::abs(double(place - a.place - (silent ? a.latency : 0))));
                }
                CHECK(furthest < 0.0015 * double(kSecond));
                player.clean();
            }
    note("the place told in the engine's state is within " + std::to_string(furthest / 48.0) + " ms of the pretended ear");
}

TEST(the_ring_shows_what_is_at_the_ear_and_nothing_once_the_device_is_gone)
{
    const Numbers song = numbersOf(makeLoud(48000, 2, 16, 9 * kSecond));
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    a.fast = 0.0003;
    a.jitter = 0.002;
    a.latency = 4800; // a tenth of a second
    player.volume(0.1);
    player.ring(true);
    player.track(makeWav(makeLoud(48000, 2, 16, 9 * kSecond)), 1);
    player.send(Kind::Play);
    player.run(1);
    const View view(player.state().ring);
    double furthest = 0;
    for (int i = 0; i < 700; ++i) {
        player.run(1);
        const int64_t time = player.output.now(), place = view.header().place(time);
        if (i < 500)
            continue;
        furthest = std::max(furthest, std::abs(double(place - a.place)));
        const std::vector<float> seen = view.heard(time, 100);
        CHECK(seen.size() == 200);
        for (size_t k = 0; k < seen.size(); ++k)
            CHECK(seen[k] == float(song[size_t(place - 100) * 2 + k]));
    }
    CHECK(furthest < 0.0015 * double(kSecond));
    player.world->plug("a", false);
    player.settle();
    const std::vector<float> seen = view.heard(player.output.now(), 480);
    CHECK(std::all_of(seen.begin(), seen.end(), [](float value) { return value == 0.0f; }));
    player.clean();
    note("the place in the ring is within " + std::to_string(furthest / 48.0) + " ms of the pretended ear");
}

TEST(a_pause_is_heard_to_its_end_and_later_the_device_is_free)
{
    const Sound song = makeLoud(48000, 2, 16, 9 * kSecond);
    const Numbers whole = numbersOf(song);
    for (const bool alone : { false, true }) {
        const Case at(alone ? "alone" : "shared");
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        player.to("", alone);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(100);
        player.send(Kind::Pause);
        player.run(20);
        const int64_t stands = player.state().clock.until;
        CHECK(stands > kSecond && stands <= kSecond + 3 * 1920);
        CHECK_SAME(player.place(), stands);
        Numbers got = heardFrom(a);
        checkSong(got, 0, whole, 0, stands - kFade, "until then");
        checkSong(got, stands - kFade, whole, stands - kFade, kFade, "the fade", 1, 0);
        checkSilent(got, stands, "the pause");

        player.run(300);
        CHECK(!player.world->streaming() && !player.state().open);
        const uint64_t wakes = player.state().wakes;
        std::this_thread::sleep_for(std::chrono::milliseconds(200));
        player.run(100);
        CHECK_SAME(player.state().wakes, wakes);

        player.send(Kind::Play);
        player.run(50);
        CHECK_SAME(a.opened, 2u);
        got = heardFrom(a);
        checkSong(got, 0, whole, stands, kFade, "going on", 0, 1);
        checkSong(got, kFade, whole, stands + kFade, kSecond / 2 - kFade, "from there");

        // Stopped, it lets the device go at once, but not before the fade is over for the ear as well.
        player.send(Kind::Stop);
        player.run(20);
        CHECK(!player.world->streaming());
        got = heardFrom(a);
        const int64_t fades = kSecond / 2 + (alone ? 960 : 1920); // behind what the device held just then
        checkSong(got, fades, whole, stands + fades, kFade, "the last fade", 1, 0);
        checkSilent(got, fades + kFade, "behind it");
        player.clean();
    }
}

TEST(the_system_plays_elsewhere_and_no_frame_is_missing)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    const Numbers whole = numbersOf(song);
    for (const bool alone : { false, true }) {
        const Case at(alone ? "alone" : "shared");
        DevicePlayer player(computer());
        const Unit &a = player.unit("a"), &b = player.unit("b");
        player.to("", alone);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(100);
        player.world->prefer("b");
        player.run(100);
        const State state = player.state();
        const int64_t joint = state.segments.back().frame; // where it goes on
        const Numbers before = heardFrom(a), after = heardFrom(b);
        checkSong(before, 0, whole, 0, joint - kFade, "on the first device");
        checkSong(before, joint - kFade, whole, joint - kFade, kFade, "its fade", 1, 0);
        checkSilent(before, joint, "the first device then");
        checkSong(after, kFade, whole, joint + kFade, kSecond / 2, "on the second device");
        CHECK(std::abs(after[0]) < 0.01);
        CHECK(state.phase == Phase::Playing && state.results.back().kind != Result::Kind::OutputFailed);
        CHECK_SAME(state.output.name, std::string("Loudspeakers"));
        CHECK_SAME(state.output.alone, alone);
        CHECK_SAME(a.opened, 1u);
        CHECK_SAME(b.opened, 1u);

        // A device the user has named stays, whatever the system does.
        player.to("b", alone);
        player.world->prefer("a");
        player.run(50);
        CHECK_SAME(a.opened, 1u);
        CHECK_SAME(b.opened, 1u);

        // And the song goes on where the user wants it, without anything else having changed.
        player.to("a", alone);
        player.run(50);
        CHECK_SAME(a.opened, 2u);
        CHECK(player.state().output.device == "a" && player.state().phase == Phase::Playing && a.setup.alone == alone);
        player.clean();
    }
}

TEST(the_song_goes_past_the_systems_effects_and_back_and_no_frame_is_missing)
{
    const Sound song = makeLoud(48000, 2, 16, 6 * kSecond);
    const Numbers whole = numbersOf(song);
    for (const bool alone : { false, true }) {
        const Case at(alone ? "alone" : "shared");
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        a.offers = Answer::Done;
        Numbers before;
        a.opening = [&before](Unit &unit) { before = heardFrom(unit); }; // what the stream before this one played
        player.to("", alone);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(100);
        // Nobody has asked for it: the device offers it, and the sound stays as every program's.
        CHECK(!a.setup.raw && !player.state().output.raw && player.state().output.effects.empty());
        for (const bool raw : { true, false }) {
            const Case then(raw ? "past the effects" : "and back");
            const int64_t began = player.state().segments.back().frame;
            player.to("", alone, raw);
            player.run(100);
            const State state = player.state();
            const int64_t joint = state.segments.back().frame, played = joint - began;
            CHECK(a.setup.raw == raw && a.setup.alone == alone && state.output.raw == raw && state.output.effects.empty());
            CHECK(state.phase == Phase::Playing && !state.output.trouble.failed());
            CHECK(played > kSecond / 2);
            checkSong(before, kFade, whole, began + kFade, played - 2 * kFade, "before");
            checkSong(before, played - kFade, whole, joint - kFade, kFade, "its fade", 1, 0);
            checkSilent(before, played, "and then");
            const Numbers after = heardFrom(a);
            for (size_t i = 0; i < size_t(kFade); ++i) // it comes out of silence
                CHECK(std::abs(after[i * 2]) <= std::abs(whole[(size_t(joint) + i) * 2]) * double(i) / double(kFade) + kClose);
            checkSong(after, kFade, whole, joint + kFade, kSecond / 2, "from then on");
            CHECK_SAME(a.opened, raw ? 2u : 3u);
            // Said twice, it is one wish.
            player.to("", alone, raw);
            player.run(20);
            CHECK_SAME(a.opened, raw ? 2u : 3u);
        }
        player.clean();
    }
}

TEST(past_the_effects_the_system_may_mix_in_another_way)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    const Numbers whole = numbersOf(song);
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    a.offers = Answer::Done;
    a.mix = { 48000, 4, 0x33, SampleType::F32, 32, false };
    a.rawMix = Unit().mix;
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(100);
    CHECK_SAME(player.state().given.channels, 4u);
    const int64_t heard = a.place;
    player.to("", false, true);
    player.run(100);
    State state = player.state();
    const int64_t place = state.segments.back().frame;
    CHECK(state.phase == Phase::Playing && state.given == *a.rawMix && a.setup.raw && state.output.raw);
    CHECK_SAME(a.opened, 2u); // it was asked for this mix, not found out by a failure
    CHECK(place >= heard && place - heard < kSecond / 5);
    checkSong(heardFrom(a), kFade, whole, place + kFade, kSecond / 2, "past the effects");
    player.to("");
    player.run(100);
    state = player.state();
    CHECK(state.phase == Phase::Playing && state.given == a.mix && !a.setup.raw && !state.output.raw);
    CHECK_SAME(a.opened, 3u);
    player.clean();
}

TEST(a_device_that_does_not_offer_a_way_past_the_effects_plays_as_ever_and_the_state_says_so)
{
    for (const Answer offers : { Answer::Unfit, Answer::Barred }) {
        const Case at(offers == Answer::Unfit ? "not this device" : "not this system");
        DevicePlayer player(computer());
        const Unit &a = player.unit("a"), &b = player.unit("b");
        for (const char *id : { "a", "b" })
            player.world->offer(id, offers);
        player.run(5);
        const std::string why = stays(offers, false);
        CHECK_SAME(player.state().output.effects, why); // before anybody asks, so that nobody need
        // Whoever shows this is told when it changes: that another device offers it, and another reason.
        for (const auto &[id, answer] : { std::pair { "b", Answer::Done }, std::pair { "b", offers },
                                          std::pair { "a", offers == Answer::Unfit ? Answer::Barred : Answer::Unfit },
                                          std::pair { "a", offers } }) {
            const uint64_t news = player.state().news;
            player.world->offer(id, answer);
            player.run(5);
            CHECK(player.state().news > news);
        }
        player.track(makeWav(makeLoud(48000, 2, 16, 8 * kSecond)), 1);
        player.send(Kind::Play);
        player.run(50);
        player.to("", false, true);
        player.run(50);
        State state = player.state();
        CHECK(state.phase == Phase::Playing && !state.output.raw && !state.output.trouble.failed());
        CHECK_SAME(state.output.effects, why);
        CHECK_SAME(a.opened, 1u); // and nothing was interrupted for nothing
        for (const Endpoint &one : state.output.devices)
            CHECK(!one.raw);

        // The wish holds on: another device may do it, and this one one day.
        player.world->offer("b", Answer::Done);
        player.world->prefer("b");
        player.run(100);
        state = player.state();
        CHECK(state.output.device == "b" && state.output.raw && b.setup.raw && state.output.effects.empty());
        for (const Endpoint &one : state.output.devices)
            CHECK_SAME(one.raw, one.id == "b");
        player.world->prefer("a");
        player.run(100);
        state = player.state();
        CHECK(state.output.device == "a" && !state.output.raw && !a.setup.raw && state.output.effects == why);
        CHECK_SAME(a.opened, 2u);
        player.world->offer("a", Answer::Done);
        player.run(100);
        state = player.state();
        CHECK(state.phase == Phase::Playing && state.output.raw && a.setup.raw && state.output.effects.empty());
        CHECK_SAME(a.opened, 3u);
        player.clean();
    }
}

TEST(a_device_that_refuses_the_way_past_the_effects_plays_as_before_and_is_not_asked_again_and_again)
{
    const Sound song = makeLoud(48000, 2, 16, 8 * kSecond);
    const Numbers whole = numbersOf(song);
    for (const Answer refusal : { Answer::Unfit, Answer::Failed })
        for (const bool alone : { false, true })
            for (const bool other : { false, true }) {
                const Case at(std::string(refusal == Answer::Unfit ? "unfit" : "failed") + (alone ? ", alone" : "")
                              + (other ? ", another mix" : ""));
                DevicePlayer player(computer());
                Unit &a = player.unit("a");
                a.offers = Answer::Done;
                a.raw = refusal;
                if (other)
                    a.rawMix = Format { 96000, 2, 3, SampleType::F32, 32, false };
                player.to("", alone);
                player.track(makeWav(song), 1);
                player.send(Kind::Play);
                player.run(50);
                const int64_t heard = a.place;
                player.to("", alone, true);
                player.run(100);
                State state = player.state();
                const int64_t place = state.segments.back().frame;
                CHECK(state.phase == Phase::Playing && !state.output.raw && !a.setup.raw && a.setup.alone == alone);
                CHECK(!state.output.trouble.failed()); // it plays
                CHECK_SAME(state.output.effects, stays(Answer::Done, true));
                CHECK(state.output.devices.front().raw); // that is what it still says of itself
                CHECK(place >= heard && place - heard < kSecond / 5);
                checkSong(heardFrom(a), kFade, whole, place + kFade, kSecond / 4, "as before");
                const uint32_t opened = a.opened;
                const int refused = a.refused;
                CHECK(refused > 0);

                // Any news of the devices, a pause and another start: nobody asks it again, and nothing is interrupted.
                player.world->prefer("a");
                player.run(20);
                CHECK_SAME(a.opened, opened);
                player.send(Kind::Pause);
                player.run(400);
                CHECK(!player.state().open);
                player.send(Kind::Play);
                player.run(20);
                CHECK(player.state().open && a.refused == refused && a.opened == opened + 1);

                // The user's word does.
                player.to("", alone);
                player.run(20);
                CHECK(player.state().output.effects.empty() && a.opened == opened + 1);
                a.raw = Answer::Done;
                player.to("", alone, true);
                player.run(50);
                state = player.state();
                CHECK(state.phase == Phase::Playing && state.output.raw && a.setup.raw && state.output.effects.empty());
                player.clean();
            }
}

TEST(a_device_that_refuses_before_it_is_opened_interrupts_nothing)
{
    for (const Answer refusal : { Answer::Unfit, Answer::Failed }) {
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        a.offers = Answer::Done;
        a.raw = refusal;
        a.forthright = true;
        player.track(makeWav(makeLoud(48000, 2, 16, 4 * kSecond)), 1);
        player.send(Kind::Play);
        player.run(50);
        player.to("", false, true);
        player.run(50);
        const State state = player.state();
        CHECK(state.phase == Phase::Playing && !state.output.raw && !state.output.trouble.failed());
        CHECK_SAME(state.output.effects, stays(Answer::Done, true));
        CHECK_SAME(a.opened, 1u);
        CHECK_SAME(a.refused, 1);
        player.clean();
    }
}

TEST(a_device_that_stops_again_and_again_past_the_effects_goes_on_with_them)
{
    const Sound song = makeLoud(48000, 2, 16, 12 * kSecond);
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    a.offers = Answer::Done;
    int openings = 0;
    a.opening = [&openings](Unit &unit) { unit.stalled = ++openings < 4; }; // it takes three streams and plays none of them
    player.track(makeWav(song), 1);
    player.to("", false, true);
    player.send(Kind::Play);
    player.run(600);
    const State state = player.state();
    CHECK(state.phase == Phase::Playing && !state.output.trouble.failed());
    CHECK(!state.output.raw && !a.setup.raw && state.output.effects == stays(Answer::Done, true));
    CHECK_SAME(a.opened, 4u);
    checkSong(heardFrom(a), kFade, numbersOf(song), kFade, kSecond, "from its beginning");
    player.clean();
}

TEST(a_device_that_takes_nothing_at_all_has_not_refused_the_way_past_the_effects)
{
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    a.offers = Answer::Done;
    a.raw = Answer::Failed;
    a.opening = [](Unit &unit) { unit.mix.channels = unit.mix.channels == 2 ? 4u : 2u, unit.mix.layout ^= 0x30; };
    player.track(makeWav(makeLoud(48000, 2, 16, kSecond)), 1);
    player.to("", false, true);
    player.send(Kind::Play);
    player.run(50);
    const State state = player.state();
    CHECK(state.phase == Phase::Paused && failedWithReason(state) && state.output.trouble.failed());
    CHECK(state.output.effects.empty());
    player.clean();
}

TEST(an_unplugged_device_pauses_the_song_where_it_was_heard_last)
{
    const Sound song = makeLoud(48000, 2, 16, 6 * kSecond);
    const Numbers whole = numbersOf(song);
    const char *const ways[] = { "first it goes, then the system names another", "the other way round", "a device the user named",
                                 "one that says its place ten times a second" };
    for (int way = 0; way < 4; ++way) {
        const Case at(ways[way]);
        DevicePlayer player(computer());
        Unit &a = player.unit("a"), &b = player.unit("b");
        a.rare = way == 3 ? 0.1 : 0.0;
        player.to(way == 2 ? "a" : "");
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(105); // the last word about its place is some hundredths old
        const int64_t heard = a.place;
        if (way == 1) {
            player.world->prefer("b");
            player.settle();
        }
        player.world->plug("a", false);
        if (way != 1)
            player.world->prefer("b");
        player.run(100);
        State state = player.state();
        CHECK(state.phase == Phase::Paused && !state.open);
        CHECK(failedWithReason(state));
        CHECK_SAME(b.opened, 0u); // the loudspeakers do not take over from the headphones
        const int64_t place = player.place();
        CHECK(std::abs(place - heard) <= 2);
        CHECK_SAME(state.output.ready, way != 2);

        if (way == 2) {
            player.world->plug("a", true);
            player.run(50);
            state = player.state();
            CHECK(state.phase == Phase::Paused && state.output.ready); // shown, and nothing more
            CHECK_SAME(a.opened, 1u);
        }
        player.send(Kind::Play);
        player.run(100);
        const Numbers got = heardFrom(way == 2 ? a : b);
        CHECK_SAME(a.opened, way == 2 ? 2u : 1u);
        checkSong(got, kFade, whole, place + kFade, kSecond / 2, "going on");
        CHECK(!player.state().output.trouble.failed());
        player.clean();
    }
}

TEST(a_computer_without_a_device_says_why_and_takes_the_first_that_comes)
{
    const Sound song = makeLoud(48000, 2, 16, 3 * kSecond);
    std::string said[2];
    for (const bool off : { false, true }) {
        const Case at(off ? "its sound service is stopped" : "it has no device");
        DevicePlayer player(computer());
        const auto change = [&](bool there) {
            if (off) {
                player.world->serve(there);
            } else {
                for (const char *id : { "a", "b" })
                    player.world->plug(id, there);
                player.world->prefer(there ? "a" : "");
            }
            player.run(5);
        };
        change(false);
        State state = player.state();
        CHECK(state.output.devices.empty() && !state.output.ready && state.output.trouble.failed()); // told before anybody plays
        said[off] = state.output.trouble.text;
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(20);
        state = player.state();
        CHECK(state.phase == Phase::Paused && failedWithReason(state));
        CHECK_SAME(state.results.back().reason.text, said[off]);
        CHECK_SAME(state.output.trouble.text, said[off]);
        change(true);
        state = player.state();
        CHECK(state.output.devices.size() == 2 && state.output.ready && !state.output.trouble.failed());
        player.send(Kind::Play);
        player.run(400);
        CHECK(player.state().phase == Phase::Ended);
        player.clean();
    }
    CHECK(said[0] != said[1]); // the user has to do something else

    // It stops while a song is playing.
    DevicePlayer player(computer());
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(50);
    player.world->serve(false);
    player.run(20);
    const State state = player.state();
    CHECK(state.phase == Phase::Paused && failedWithReason(state));
    CHECK_SAME(state.results.back().reason.text, said[1]);
    const int64_t place = player.place();
    player.world->serve(true);
    player.run(5);
    player.send(Kind::Play);
    player.run(50);
    checkSong(heardFrom(player.unit("a")), kFade, numbersOf(song), place + kFade, kSecond / 4, "when it runs again");
    player.clean();
}

TEST(headphones_pulled_out_of_a_device_that_stays_pause_the_song)
{
    // Many computers have one device for the headphones and the loudspeakers, and the system changes over by itself.
    const Sound song = makeLoud(48000, 2, 16, 6 * kSecond);
    for (const bool later : { false, true }) {
        const Case at(later ? "plugged in while it played" : "in it from the start");
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        a.worn = !later;
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(50);
        if (later) {
            a.worn = true;
            player.world->prefer("a"); // any news
            player.run(50);
            CHECK(player.state().phase == Phase::Playing);
            CHECK_SAME(a.opened, 1u);
        }
        player.world->pull("a");
        player.run(50);
        CHECK(player.state().phase == Phase::Paused && failedWithReason(player.state()));
        const int64_t place = player.place();
        player.send(Kind::Play); // the user wants it on the loudspeakers
        player.run(50);
        CHECK(player.state().phase == Phase::Playing);
        checkSong(heardFrom(a), kFade, numbersOf(song), place + kFade, kSecond / 4, "on the loudspeakers");
        player.clean();
    }
}

TEST(a_system_that_converts_for_us_is_given_its_own_format_all_the_same)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    const Numbers whole = numbersOf(song);
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    a.converts = true;
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(50);
    player.world->remix("a", { 48000, 2, 3, SampleType::S16, 16, false });
    player.run(50);
    const State state = player.state();
    CHECK(state.phase == Phase::Playing && state.given.type == SampleType::S16 && a.setup.format == a.mix);
    CHECK_SAME(a.opened, 2u);
    checkSong(heardFrom(a), kFade, whole, state.segments.back().frame + kFade, kSecond / 4, "in the new format");
    player.clean();
}

TEST(a_device_is_asked_for_its_format_only_when_something_has_changed)
{
    const Bytes file = makeWav(makeLoud(48000, 2, 16, 4 * kSecond));
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    player.track(file, 1);
    player.next(file, 2, 1); // it stands ready, so with every step the engine sees whether it fits the stream
    player.send(Kind::Play);
    player.run(50);
    int asked = a.asked;
    for (int i = 0; i < 50; ++i) {
        player.volume(i % 2 == 0 ? 0.4 : 0.5);
        player.run(1);
    }
    CHECK_SAME(a.asked, asked);
    player.world->prefer("a"); // any news
    player.run(5);
    CHECK(a.asked > asked);
    asked = a.asked;
    player.run(5);
    CHECK_SAME(a.asked, asked);
    player.clean();
}

TEST(volume_mute_and_pause_act_at_once_however_long_the_system_takes_to_answer)
{
    const Bytes file = makeWav(Sound { 48000, 2, 16, std::vector<int32_t>(size_t(40 * kSecond), 16384) }); // half of full scale
    DevicePlayer player(computer());
    player.track(file, 1);
    player.send(Kind::Play);
    player.run(50);
    struct Hesitation {
        explicit Hesitation(World &of) : world(of) { world.hesitate(true); }
        ~Hesitation() { world.hesitate(false); }
        World &world;
    };
    {
        const Hesitation all(*player.world);
        while (!player.world->asked())
            std::this_thread::yield();
        const auto calm = [&player] { // the engine's control thread stands, and is not waited for. The others mix ahead
            while (!(player.world->calm() && player.engine.settled(true, false) && player.world->calm()))
                std::this_thread::yield();
        };
        const auto becomes = [&](double level, const char *what) {
            const Case at(what);
            for (int i = 0; i < 30; ++i) {
                calm();
                player.world->tick();
            }
            calm();
            const Numbers got = heardFrom(player.unit("a"));
            for (size_t i = got.size() - 960; i < got.size(); ++i)
                CHECK(std::abs(got[i] - level) <= kClose);
        };
        player.volume(0.2);
        becomes(0.1, "softer");
        player.mute(true);
        becomes(0.0, "muted");
        player.mute(false);
        player.volume(std::numeric_limits<double>::quiet_NaN()); // none
        player.engine.command({ 1, Kind::Volume, 0, 0, nullptr, 0.0, false, {} }); // and one that comes too late
        becomes(0.1, "no longer muted");
        player.send(Kind::Pause);
        becomes(0.0, "paused");
        player.send(Kind::Play);
        becomes(0.1, "going on");
        player.send(Kind::Pause);
        becomes(0.0, "paused again");
        const State state = player.state();
        CHECK(state.phase == Phase::Playing && state.volume == 1.0); // the answers are still to come
    }
    player.run(5);
    const State state = player.state();
    CHECK(state.phase == Phase::Paused && !state.muted);
    CHECK_SAME(state.volume, 0.2);
    player.clean();
}

TEST(another_format_or_a_device_that_stops_goes_on_by_itself)
{
    const Sound song = makeLoud(48000, 2, 16, 12 * kSecond);
    const Numbers whole = numbersOf(song);
    DevicePlayer player(computer());
    Unit &a = player.unit("a");
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(100);

    int64_t heard = a.place;
    player.world->remix("a", { 48000, 4, 0x33, SampleType::F32, 32, false });
    player.run(100);
    State state = player.state();
    int64_t place = state.segments.back().frame;
    CHECK(std::abs(place - heard) <= 2);
    CHECK(state.phase == Phase::Playing && state.given.channels == 4);
    CHECK_SAME(a.opened, 2u);
    const Numbers wide = heardFrom(a);
    for (size_t i = size_t(kFade); i < size_t(kSecond / 2); ++i)
        for (size_t c = 0; c < 4; ++c)
            CHECK_SAME(wide[i * 4 + c], c < 2 ? whole[(size_t(place) + i) * 2 + c] : 0.0);

    player.world->remix("a", Unit().mix);
    player.run(100);
    // It stops taking sound, and works again once it is opened anew.
    heard = player.place();
    a.stalled = a.heals = true;
    player.run(200);
    state = player.state();
    CHECK(state.phase == Phase::Playing);
    CHECK_SAME(a.opened, 4u);
    place = state.segments.back().frame;
    CHECK(std::abs(place - heard) <= 2);
    checkSong(heardFrom(a), kFade, whole, place + kFade, kSecond / 4, "after it had stopped");

    // It stops again and again: then the player stops too, and says so.
    heard = player.place();
    a.stalled = true;
    a.heals = false;
    player.run(900);
    state = player.state();
    CHECK(state.phase == Phase::Paused && failedWithReason(state));
    CHECK(a.opened <= 8);
    place = player.place();
    CHECK(std::abs(place - heard) <= 2);
    a.stalled = false;
    player.send(Kind::Play);
    player.run(100);
    checkSong(heardFrom(a), kFade, whole, place + kFade, kSecond / 2, "when it works again");
    player.clean();
}

TEST(a_format_that_changes_at_the_last_moment_is_mixed_for_again)
{
    const Sound song = makeLoud(48000, 2, 16, 3 * kSecond);
    const Numbers whole = numbersOf(song);
    for (const bool always : { false, true }) {
        const Case at(always ? "each time" : "once");
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        int turn = 0;
        a.opening = [&turn, always](Unit &unit) {
            if (turn++ % 2 == 0 && (always || turn == 1)) {
                const bool wide = unit.mix.channels == 4;
                unit.mix = { 48000, wide ? 2u : 4u, wide ? 0x3u : 0x33u, SampleType::F32, 32, false };
            }
        };
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(50);
        const State state = player.state();
        if (always) {
            CHECK(state.phase == Phase::Paused && failedWithReason(state));
        } else {
            CHECK(state.phase == Phase::Playing && state.given.channels == 4);
            const Numbers got = heardFrom(a);
            for (size_t i = 0; i < size_t(kSecond / 4); ++i)
                CHECK(got[i * 4] == whole[i * 2] && got[i * 4 + 1] == whole[i * 2 + 1]);
        }
        player.clean();
    }
}

TEST(a_computer_too_busy_makes_a_counted_gap_and_nothing_is_skipped)
{
    const Sound song = makeLoud(48000, 2, 16, 8 * kSecond);
    const Numbers whole = numbersOf(song);
    for (const bool alone : { false, true }) {
        const Case at(alone ? "alone" : "shared");
        DevicePlayer player(computer());
        Unit &a = player.unit("a");
        player.to("", alone);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(100);
        a.asleep = 10;
        int64_t last = player.place();
        for (int i = 0; i < 500; ++i) {
            player.run(1);
            CHECK(player.place() >= last);
            last = player.place();
        }
        CHECK(a.dry > 0);
        CHECK_SAME(player.state().output.gaps, uint64_t(1));
        const Numbers got = heardFrom(a);
        int64_t gap = kSecond;
        while (got[size_t(gap) * 2] == whole[size_t(gap) * 2] && got[size_t(gap) * 2 + 1] == whole[size_t(gap) * 2 + 1])
            ++gap;
        checkSong(got, gap + a.dry, whole, gap, 4 * kSecond, "behind the gap");
        CHECK(std::abs(last - a.place) < kSecond / 500); // and the clock has found back to the ear
        CHECK(player.state().phase == Phase::Playing);
        player.clean();
    }
}

TEST(nobody_hears_anything_without_a_consent)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    const auto start = [&song](DevicePlayer &player, bool alone = false) {
        player.to("", alone);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(20);
    };
    const auto refused = [&start](std::optional<Consent> consent, bool alone = false) {
        const auto world = computer();
        world->real = true;
        DevicePlayer player(world, std::move(consent));
        start(player, alone);
        CHECK(player.state().phase == Phase::Paused && failedWithReason(player.state()));
        CHECK_SAME(player.unit("a").asked + player.unit("b").asked, 0); // not even a question that touches a device
    };
    const Consent fine { "a pretended song", -40.0, 2, false };
    refused({});
    refused(Consent {});
    refused(Consent { "", -40.0, 2, false });
    refused(Consent { fine.what, -39.9, 2, false });
    refused(Consent { fine.what, std::numeric_limits<double>::quiet_NaN(), 2, false });
    refused(Consent { fine.what, -40.0, 0, false });
    refused(Consent { fine.what, -40.0, 3 * 3600, false });
    refused(fine, true); // the device alone was not agreed

    const auto world = computer();
    world->real = true;
    DevicePlayer player(world, fine);
    start(player);
    player.run(80);
    const Unit &a = player.unit("a");
    const Numbers whole = numbersOf(song);
    Numbers got = heardFrom(a);
    for (size_t i = 0; i < got.size(); ++i) {
        CHECK(std::abs(got[i]) <= 0.01);
        CHECK(i >= 480 || std::abs(got[i]) <= 0.001); // it begins out of silence
        CHECK(i < 9600 || std::abs(got[i] - whole[i] * 0.01) < 1e-8);
    }
    CHECK(!player.state().pure);
    // What a wish for the speakers took of the loudness comes back no further than that: here it is the right side's 12 dB,
    // and there is no room for them.
    Wishing wishes;
    wishes.room.places[0].level = 12.0;
    player.sound(wishes);
    player.run(20);
    got = heardFrom(a);
    const double quieter = std::pow(10.0, 12.0 / 20.0);
    for (size_t i = got.size() - 9600; i < got.size(); i += 2) {
        CHECK(std::abs(got[i] - whole[i] * 0.01) < 1e-8);
        CHECK(std::abs(got[i + 1] - whole[i + 1] * 0.01 / quieter) < 1e-8);
    }
    player.run(400);
    CHECK(player.state().phase == Phase::Paused && failedWithReason(player.state()));
    CHECK(int64_t(heardFrom(a).size() / 2) <= 2 * kSecond + 480); // two seconds were agreed
    player.send(Kind::Play);
    player.run(50);
    CHECK(player.state().phase == Phase::Paused && failedWithReason(player.state()));
    CHECK_SAME(a.opened, 1u);
    player.clean();
}

TEST(the_listeners_own_press_on_play_opens_a_device_and_nothing_else_does)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond), after = makeLoud(44100, 2, 16, 88200, 2);
    const auto world = computer();
    world->real = true;
    DevicePlayer player(world, listenersRoad(pretended(world)));
    const Unit &a = player.unit("a"), &b = player.unit("b");
    player.track(makeWav(song), 1);
    player.next(makeWav(after), 2, 1);
    player.run(10);
    CHECK(player.state().phase == Phase::Paused);
    player.send(Kind::Play); // by a program, not by a hand
    player.run(10);
    CHECK(player.state().phase == Phase::Paused && failedWithReason(player.state()));
    CHECK_SAME(a.asked + b.asked, 0); // not even a question that touches a device

    player.press();
    player.send(Kind::Play);
    player.run(100);
    State state = player.state();
    CHECK(state.phase == Phase::Playing && !state.output.alone && !state.output.trouble.failed());
    CHECK(state.volume > 0.0 && state.volume <= 0.01); // soft, and so it is from the first frame on
    const Numbers got = heardFrom(a), whole = numbersOf(song);
    CHECK_SAME(int64_t(got.size()), 2 * kSecond);
    for (size_t i = 0; i < got.size(); ++i)
        CHECK(std::abs(got[i] - whole[i] * state.volume) < 1e-8);

    // From then on it is a player like any other: a pause, another song and another device need no new press.
    player.send(Kind::Pause);
    player.run(400);
    CHECK(!player.state().open);
    player.send(Kind::Play);
    player.run(20);
    CHECK(player.state().open);
    player.jump(2);
    player.to("b");
    player.run(50);
    state = player.state();
    CHECK(state.phase == Phase::Playing && state.track == 2 && state.output.device == "b" && b.opened == 1);
    // Only alone it never has one.
    player.to("b", true);
    player.run(50);
    CHECK(player.state().phase == Phase::Paused && failedWithReason(player.state()));
    CHECK_SAME(b.opened, 1u);
    player.clean();
}

TEST(an_apps_sound_is_heard_at_its_own_volume_from_the_first_frame_and_never_alone)
{
    const Sound song = makeLoud(48000, 2, 16, 2 * kSecond);
    const auto world = computer();
    world->real = true;
    world->units.at("a").offers = Answer::Done;
    const Road road = appsRoad(pretended(world), 0.25);
    CHECK(!road.press && road.volume == 0.25);
    CHECK(!road.devices->needsConsent());
    std::unique_ptr<Stream> stream;
    CHECK(road.devices->takes({ "a", Unit().mix, false, true }) == Answer::Barred);
    CHECK(road.devices->open({ "a", Unit().mix, false, true }, stream) == Answer::Barred && !stream);

    // The file is known before anything is heard, and what makes it softer then counts from its first frame on.
    for (const double level : { 0.25, 0.25 * 0.7071 }) {
        const Case at("at " + std::to_string(level));
        const auto here = computer();
        here->real = true;
        DevicePlayer player(here, appsRoad(pretended(here), 0.25));
        const Unit &a = player.unit("a");
        player.track(makeWav(song), 1);
        player.run(10);
        CHECK(player.state().phase == Phase::Paused && !player.state().open);
        CHECK_SAME(a.opened, 0u); // so far it is only read
        if (level != 0.25)
            player.volume(level);
        player.send(Kind::Play);
        player.run(50);
        const State state = player.state();
        CHECK(state.phase == Phase::Playing && !state.output.alone && !state.output.trouble.failed());
        const Numbers got = heardFrom(a), whole = numbersOf(song);
        CHECK_SAME(int64_t(got.size()), kSecond);
        for (size_t i = 0; i < got.size(); ++i)
            CHECK(std::abs(got[i] - whole[i] * level) < 1e-8);
        player.run(200);
        CHECK(player.state().phase == Phase::Ended);
        player.clean();
    }

    // Whoever asks for the device alone gets none.
    DevicePlayer player(world, appsRoad(pretended(world), 0.25));
    player.to("", true);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(20);
    CHECK(player.state().phase == Phase::Paused && failedWithReason(player.state()));
    CHECK_SAME(player.unit("a").opened, 0u);
}

TEST(the_door_to_the_devices_lets_nobody_through_before_the_press_and_nobody_alone)
{
    const auto world = computer();
    world->real = true;
    world->units.at("a").offers = Answer::Done;
    world->units.at("a").rawMix = Format { 96000, 2, 3, SampleType::F32, 32, false };
    const Road road = listenersRoad(pretended(world));
    CHECK(road.volume > 0.0 && road.volume <= 0.01);
    const Setup shared { "a", Unit().mix, false, false }, alone { "a", Unit().mix, false, true };
    for (const bool pressed : { false, true }) {
        const Case at(pressed ? "pressed" : "not yet pressed");
        if (pressed)
            road.press();
        const Answer answer = pressed ? Answer::Done : Answer::Barred;
        std::vector<Endpoint> all;
        CHECK(road.devices->list(all) == Answer::Done && all.size() == 2); // that is written down
        CHECK(road.devices->needsConsent() != pressed);
        CHECK(road.devices->bypasses("a") == Answer::Done && road.devices->bypasses("b") == Answer::Unfit); // and that
        Format mix;
        CHECK(road.devices->mix("a", false, mix) == answer);
        CHECK(road.devices->mix("a", true, mix) == answer && (!pressed || mix == *world->units.at("a").rawMix));
        CHECK(road.devices->takes(alone) == Answer::Barred);
        std::unique_ptr<Stream> stream;
        CHECK(road.devices->open(alone, stream) == Answer::Barred && !stream);
        CHECK(road.devices->open(shared, stream) == answer && (stream != nullptr) == pressed);
    }
    CHECK_SAME(world->wrong(), std::string());
}

TEST(without_a_consent_the_last_guard_holds_at_full_scale_and_changes_nothing_below)
{
    for (const SampleType type : { SampleType::F32, SampleType::S16 }) {
        const bool real = type == SampleType::F32;
        const Case at(real ? "numbers without an end" : "whole numbers");
        const auto world = computer();
        world->units["a"].takes = [type](const Setup &one) { return one.format.type == type; };
        DeviceOutput output(pretended(world), {}, 1.0, true);
        DeviceTable table;
        table.other.alone = true;
        output.devices(std::make_shared<const DeviceTable>(table));
        CHECK(!output.route("a").failed());
        Planned planned;
        CHECK(!output.open(kSong, planned).failed());
        const Format &given = planned.format;
        const uint32_t frames = output.wait(), least = 8 / given.channels + 1;
        CHECK(frames >= least && given.type == type);
        const float floats[] = { 1.0f, -1.0f, 400.0f, -std::numeric_limits<float>::infinity(), std::numeric_limits<float>::quiet_NaN(), 0.7f, -0.3f };
        const double held[] = { 1, -1, 1, -1, 0, double(0.7f), double(-0.3f) };
        const int16_t whole[] = { INT16_MAX, INT16_MIN, 5, -5, 0, 1, -1 };
        Bytes bytes(size_t(frames) * given.frameBytes());
        for (size_t i = 0; i < size_t(frames) * given.channels; ++i)
            std::memcpy(bytes.data() + i * sampleBytes(type), real ? static_cast<const void *>(&floats[i % 7]) : &whole[i % 7], sampleBytes(type));
        output.give(bytes.data(), frames);
        Unit heard;
        heard.setup = world->units["a"].setup;
        heard.played = world->held();
        const Numbers got = heardFrom(heard);
        CHECK_SAME(got.size(), size_t(frames) * given.channels);
        for (size_t i = 0; i < got.size(); ++i)
            CHECK(got[i] == (real ? held[i % 7] : double(whole[i % 7]) / 32768.0));
        output.close();
        CHECK_SAME(world->wrong(), std::string());
    }
}

TEST(the_last_guard_holds_whatever_is_wrong_above_it)
{
    // The output alone, given full scale and worse, in every way to store a number.
    struct Row {
        SampleType type;
        uint32_t bits;
        bool packed;
    };
    for (const Row &row : { Row { SampleType::S16, 16, false }, Row { SampleType::S32, 24, true }, Row { SampleType::S32, 24, false },
                            Row { SampleType::S32, 32, false }, Row { SampleType::F32, 32, false } }) {
        const Case at(std::to_string(row.bits) + " bits" + (row.packed ? ", packed" : ""));
        const auto world = computer();
        world->real = true;
        world->units["a"].takes = [row](const Setup &one) {
            return one.format.type == row.type && one.format.bits == row.bits && one.packed == row.packed;
        };
        DeviceOutput output(pretended(world), Consent { "a test of the guard", -46.0, 1, true });
        DeviceTable table;
        table.other.alone = true;
        output.devices(std::make_shared<const DeviceTable>(table));
        CHECK(!output.route("a").failed());
        Planned planned;
        CHECK(!output.open(kSong, planned).failed());
        const Format &given = planned.format;
        const uint32_t frames = output.wait();
        CHECK(frames > 0 && frames <= output.most());
        Bytes bytes(size_t(frames) * given.frameBytes());
        for (size_t i = 0; i < size_t(frames) * given.channels; ++i) {
            const float floats[] = { 1.0f, -1.0f, 400.0f, -std::numeric_limits<float>::infinity(), std::numeric_limits<float>::quiet_NaN() };
            const auto small = int16_t(i % 2 ? INT16_MAX : INT16_MIN);
            const auto large = int32_t(i % 2 ? INT32_MAX : INT32_MIN);
            uint8_t *to = bytes.data() + i * sampleBytes(given.type);
            if (row.type == SampleType::F32)
                std::memcpy(to, &floats[i % 5], 4);
            else if (row.type == SampleType::S16)
                std::memcpy(to, &small, 2);
            else
                std::memcpy(to, &large, 4);
        }
        output.give(bytes.data(), frames);
        Unit held;
        held.setup = world->units["a"].setup;
        held.played = world->held();
        const Numbers got = heardFrom(held);
        CHECK_SAME(got.size(), size_t(frames) * given.channels);
        const double most = std::pow(10.0, -46.0 / 20.0) * 1.000001; // the nearest 32 bit float may lie above it
        for (const double value : got)
            CHECK(std::abs(value) <= most);
        CHECK(std::any_of(got.begin(), got.end(), [most](double value) { return std::abs(value) > most * 0.99; }));
        CHECK(row.type != SampleType::F32 || got[4] == 0.0);
        output.close();
        CHECK_SAME(world->wrong(), std::string());
    }
}

// Ends an engine while its device plays on by itself, no faster than one does: the engine may need a while to begin with it.
static void close(std::unique_ptr<Engine> &engine, World &world, bool plays = true)
{
    std::atomic<bool> over { false };
    std::thread somebody([&] {
        engine.reset();
        over.store(true);
    });
    while (!over.load()) {
        if (plays && world.streaming() && world.calm())
            world.tick();
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    somebody.join();
    CHECK(!world.streaming());
    CHECK_SAME(world.wrong(), std::string());
}

TEST(what_is_heard_fades_before_the_engine_ends_if_the_device_still_answers)
{
    // One steady value at half of full scale, so that every step in the sound is a crackle.
    const Bytes file = makeWav(Sound { 48000, 2, 16, std::vector<int32_t>(size_t(20 * kSecond), 16384) });
    for (const bool answers : { true, false }) {
        const Case at(answers ? "it answers" : "it does not play any more");
        const auto world = computer();
        DeviceOutput output(pretended(world));
        auto engine = std::make_unique<Engine>(output, std::chrono::milliseconds(answers ? 3000 : 200));
        engine->command({ 1, Kind::Track, 1, 0, DevicePlayer::reading(file), 1.0, false, {} });
        engine->command({ 2, Kind::Play, 0, 0, nullptr, 1.0, false, {} });
        const auto settle = [&] {
            while (!(world->calm() && engine->settled() && world->calm()))
                std::this_thread::yield();
        };
        for (int i = 0; i < 50; ++i) {
            settle();
            world->tick();
        }
        settle();
        world->units.at("a").stalled = !answers;
        close(engine, *world, answers);
        if (!answers)
            continue; // that it ends at all is what counts
        const Numbers got = heardFrom(world->units.at("a"));
        CHECK(got.size() > size_t(kSecond / 2) && got[size_t(kSecond / 2)] == 0.5);
        CHECK(got.back() <= 0.5 / double(kFade) + kClose); // its last frame may be the very last of the fade
        for (size_t i = 2; i < got.size(); ++i)
            CHECK(std::abs(got[i] - got[i - 2]) <= 0.5 / double(kFade) + kClose);
    }
}

TEST(a_sound_whose_engine_is_ended_as_soon_as_it_is_over_is_heard_to_its_last_frame)
{
    // Told to be over it is when the device has been given everything, and that still lies between it and the ear. An app ends
    // the engine of its short sound right then.
    const Sound song = makeLoud(48000, 2, 16, kSecond / 2);
    const auto world = computer();
    world->real = true;
    Road road = appsRoad(pretended(world), 1.0);
    DeviceOutput output(std::move(road.devices));
    auto engine = std::make_unique<Engine>(output, std::chrono::milliseconds(3000));
    engine->command({ 1, Kind::Track, 1, 0, DevicePlayer::reading(makeWav(song)), 1.0, false, {} });
    engine->command({ 2, Kind::Play, 0, 0, nullptr, 1.0, false, {} });
    for (int i = 0; engine->state().phase != Phase::Ended; ++i) {
        CHECK(i < 200);
        while (!(world->calm() && engine->settled() && world->calm()))
            std::this_thread::yield();
        if (engine->state().phase != Phase::Ended)
            world->tick();
    }
    CHECK(!world->held().empty());
    close(engine, *world);
    const Numbers got = heardFrom(world->units.at("a")), whole = numbersOf(song);
    CHECK(got.size() >= whole.size());
    CHECK(std::equal(whole.begin(), whole.end(), got.begin()));
}

TEST(a_player_can_be_closed_whatever_its_devices_do)
{
    const Bytes file = makeWav(makeLoud(48000, 2, 16, 4 * kSecond));
    for (uint64_t seed = 1; seed <= 40; ++seed) {
        const Case at("seed " + std::to_string(seed));
        Random random(seed);
        const auto world = computer();
        DevicePlayer player(world);
        player.to("", random.below(2) == 0);
        player.track(file, 1);
        player.send(Kind::Play);
        for (int i = int(random.below(30)); i >= 0; --i) {
            const std::string one = random.below(2) ? "a" : "b";
            switch (random.below(9)) {
            case 0: world->plug(one, false); break;
            case 1: world->plug(one, true); break;
            case 2: world->prefer(one); break;
            case 3: world->remix(one, { random.below(2) ? 48000u : 44100u, 2, 3, SampleType::F32, 32, false }); break;
            case 4: player.send(Kind::Seek, random.below(3 * kSecond)); break;
            case 5: player.send(Kind::Pause); break;
            case 6: player.to(random.below(2) ? one : "", random.below(2) == 0); break;
            case 7: world->tick(); break;
            default: player.run(int(random.below(8)));
            }
            if (random.below(3))
                player.send(Kind::Play);
        }
        CHECK_SAME(world->wrong(), std::string());
        CHECK_SAME(player.state().breaches, uint64_t(0));
    }
}

// What is remembered for each device (Player_Settings_Store.md, 5).

namespace {

// The song from `frame` on, times a level: on a device that takes 32 bit floats the product is rounded.
void checkLevel(const Numbers &got, int64_t at, const Numbers &song, int64_t frame, int64_t count, double level, const char *what)
{
    if (at < 0 || frame < 0 || size_t(at + count) * 2 > got.size() || size_t(frame + count) * 2 > song.size())
        fail(what, 0, "is too short: " + std::to_string(got.size() / 2) + " frames");
    for (size_t i = 0; i < size_t(count) * 2; ++i)
        if (!(std::abs(got[size_t(at) * 2 + i] - song[size_t(frame) * 2 + i] * level) <= kClose))
            fail(what, 0, "has another level at frame " + std::to_string(i / 2));
}

// No frame of `got` is louder than the song's own, from `frame` on, times `level`.
void checkSofter(const Numbers &got, const Numbers &song, int64_t frame, int64_t count, double level, const char *what)
{
    for (size_t i = 0; i < size_t(count) * 2; ++i)
        if (!(std::abs(got.at(i)) <= std::abs(song.at(size_t(frame) * 2 + i)) * level + kClose))
            fail(what, 0, "is too loud at frame " + std::to_string(i / 2));
}

DeviceRow rowOf(const std::string &device, double volume)
{
    DeviceRow row;
    row.device = device, row.volume = volume;
    return row;
}

Result answerOf(const State &state, uint64_t number)
{
    for (const Result &one : state.results)
        if (one.of == number && (one.kind == Result::Kind::Done || one.kind == Result::Kind::Refused))
            return one;
    fail("results", 0, "no answer to command " + std::to_string(number));
}

} // namespace

TEST(a_device_nobody_knows_is_never_louder_than_what_was_heard_nor_than_it_may_begin)
{
    const Sound song = makeLoud(48000, 2, 16, 8 * kSecond);
    const Numbers whole = numbersOf(song);
    for (const double most : { 0.2, 0.8 }) {
        const Case at("it may begin with " + std::to_string(most));
        const double level = std::min(0.5, most);
        DevicePlayer player(computer());
        DeviceTable table;
        table.rows = { rowOf("a", 0.5) };
        table.other.volume = most;
        player.devices(table);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(100);
        checkLevel(heardFrom(player.unit("a")), 0, whole, 0, kSecond, 0.5, "the one with a row, from its first frame on");
        CHECK(player.state().known && player.state().volume == 0.5);
        player.world->prefer("b");
        player.run(50);
        State state = player.state();
        const int64_t joint = state.segments.back().frame;
        const Numbers got = heardFrom(player.unit("b"));
        checkSofter(got, whole, joint, kSecond / 4, level, "the unknown one");
        checkLevel(got, kFade, whole, joint + kFade, kSecond / 4, level, "the unknown one behind its fade");
        CHECK(!state.known && state.volume == level);
        player.world->prefer("a"); // and what the first one had is there again
        player.run(150);
        state = player.state();
        CHECK(state.known && state.volume == 0.5);
        player.clean();
    }
}

TEST(a_louder_device_rises_and_a_softer_one_never_starts_louder)
{
    const Sound song = makeLoud(48000, 2, 16, 12 * kSecond);
    const Numbers whole = numbersOf(song);
    DevicePlayer player(computer());
    DeviceTable table;
    table.rows = { rowOf("a", 0.1), rowOf("b", 0.8) };
    player.devices(table);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(100);
    player.world->prefer("b");
    player.run(200);
    int64_t joint = player.state().segments.back().frame;
    const Numbers loud = heardFrom(player.unit("b"));
    for (int64_t i = 0; i < kSecond; ++i) { // by 20 dB a second at most
        const double most = 0.1 * std::pow(10.0, double(i) / kSecond + 0.05);
        CHECK(std::abs(loud[size_t(i) * 2]) <= std::abs(whole[size_t(joint + i) * 2]) * most + kClose);
    }
    checkLevel(loud, 3 * kSecond / 2, whole, joint + 3 * kSecond / 2, kSecond / 4, 0.8, "risen");
    player.mute(true);
    player.world->prefer("a");
    player.run(50);
    checkSofter(heardFrom(player.unit("a")), whole, 0, kSecond / 4, 0.0, "still muted");
    player.mute(false);
    player.world->prefer("b");
    player.run(200);
    player.world->prefer("a");
    player.run(50);
    joint = player.state().segments.back().frame;
    checkSofter(heardFrom(player.unit("a")), whole, joint, kSecond / 4, 0.1, "the softer one");
    player.clean();
}

TEST(a_volume_is_for_the_device_it_names_however_late_the_engine_hears_of_it)
{
    const Sound song = makeLoud(48000, 2, 16, 12 * kSecond);
    const Numbers whole = numbersOf(song);
    DevicePlayer player(computer());
    DeviceTable table;
    table.rows = { rowOf("a", 0.5), rowOf("b", 0.4) };
    player.devices(table);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(50);
    player.send(Kind::Pause);
    player.run(400);
    CHECK(!player.state().open);
    // The engine stands in the question which devices there are, and the sound is to go to the other one. The hand still moves the
    // volume of the first, which is the one in use as far as anybody knows.
    player.world->standard = "b";
    player.world->hesitate(true);
    while (!player.world->asked())
        std::this_thread::yield();
    player.volume(0.05, "a");
    player.world->hesitate(false);
    player.settle();
    CHECK(player.state().known && player.state().volume == 0.4);
    player.send(Kind::Play);
    player.run(50);
    const int64_t joint = player.state().segments.back().frame;
    checkLevel(heardFrom(player.unit("b")), kFade, whole, joint + kFade, kSecond / 4, 0.4, "the second device");

    // And now that it plays: a volume for the first is not heard for a moment, though nobody has carried it out yet.
    player.world->hesitate(true);
    while (!player.world->asked())
        std::this_thread::yield();
    player.volume(0.01, "a");
    for (int i = 0; i < 20; ++i) {
        while (!(player.world->calm() && player.engine.settled(true, false) && player.world->calm()))
            std::this_thread::yield();
        player.world->tick();
    }
    player.world->hesitate(false);
    player.run(20);
    const int64_t played = int64_t(heardFrom(player.unit("b")).size() / 2);
    checkLevel(heardFrom(player.unit("b")), kFade, whole, joint + kFade, played - kFade - 1920, 0.4, "all the time");
    player.world->prefer("a");
    player.run(50);
    CHECK(player.state().known && player.state().volume == 0.01);
    player.clean();
}

TEST(a_volume_said_at_any_moment_of_a_change_of_device_is_for_the_one_the_state_shows)
{
    // The second device comes in. At one of the questions the engine asks meanwhile somebody reads the state and says a volume, each
    // time at the next question, until there is none any more.
    const Sound song = makeLoud(48000, 2, 16, 6 * kSecond);
    const Numbers whole = numbersOf(song);
    enum class For { Shown, Nobody, Second }; // whom the volume names
    struct Way {
        const char *what;
        For who;
        double level;
        bool isKnown; // the second device has a row, which says 0.1. Else it may begin with 0.3
    };
    for (const Way &way : { Way { "the one before is turned down, and the next is unknown", For::Shown, 0.02, false },
                            Way { "a louder one without a name, and the next has its own", For::Nobody, 0.7, true },
                            Way { "one for the next, named before it is there", For::Second, 0.05, true } })
        for (const bool plays : { true, false }) { // it plays, or it is paused and the first device was let go
            int at = 0;
            for (bool isSaid = true; isSaid; ++at) {
                const Case here(std::string(way.what) + (plays ? "" : ", paused") + ", at question " + std::to_string(at));
                CHECK(at < 200);
                DevicePlayer player(computer());
                DeviceTable table;
                table.rows = { rowOf("a", 0.5) };
                if (way.isKnown)
                    table.rows.push_back(rowOf("b", 0.1));
                table.other.volume = 0.3;
                player.devices(table);
                player.track(makeWav(song), 1);
                player.send(Kind::Play);
                player.run(50);
                if (!plays) {
                    player.send(Kind::Pause);
                    player.run(400);
                    CHECK(!player.state().open);
                }
                isSaid = false;
                int asked = 0;
                bool isEarly = false; // nothing was opened on the second one yet
                State seen;
                player.world->asking = [&] {
                    if (asked++ != at)
                        return;
                    seen = player.state();
                    isEarly = player.unit("b").opened == 0;
                    player.volume(way.level, way.who == For::Shown ? seen.output.device : way.who == For::Second ? "b" : "");
                    isSaid = true;
                };
                player.world->prefer("b");
                player.run(20);
                if (!plays)
                    player.send(Kind::Play);
                player.run(80);
                player.world->asking = nullptr;
                if (!isSaid)
                    break;
                const bool isFirst = seen.output.device == "a";
                CHECK(isFirst || seen.output.device == "b");
                CHECK(seen.volume == (isFirst ? 0.5 : way.isKnown ? 0.1 : 0.3) && seen.known == (isFirst || way.isKnown));

                const bool isSecond = way.who == For::Second || !isFirst; // it was for that one
                const double level = isSecond || !way.isKnown ? way.level : 0.1;
                const State state = player.state();
                CHECK(state.output.device == "b" && state.volume == level && state.known == (isSecond || way.isKnown));
                // What lies in the device already is heard as it was, and the volume takes a moment.
                const int64_t behind = isEarly ? 0 : kSecond / 5, joint = state.segments.back().frame;
                Numbers got = heardFrom(player.unit("b"));
                CHECK(got.size() > size_t(behind) * 2);
                got.erase(got.begin(), got.begin() + ptrdiff_t(behind) * 2);
                checkSofter(got, whole, joint + behind, kSecond / 4, level, "the second device");

                player.world->prefer("a");
                player.run(50);
                CHECK(player.state().known && player.state().volume == (isSecond ? 0.5 : way.level));
                player.clean();
            }
            CHECK(at > 5); // there are that many questions at least
        }
}

TEST(as_long_as_nobody_tells_the_devices_apart_there_is_one_volume)
{
    const Sound song = makeLoud(48000, 2, 16, 8 * kSecond);
    const Numbers whole = numbersOf(song);
    DevicePlayer player(computer());
    player.volume(0.3);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(50);
    player.world->prefer("b");
    player.run(50);
    player.volume(0.1);
    player.run(20);
    CHECK(player.state().volume == 0.1 && !player.state().known);
    player.world->prefer("a");
    player.run(50);
    const State state = player.state();
    CHECK(state.output.device == "a" && state.volume == 0.1 && !state.known);
    checkSofter(heardFrom(player.unit("a")), whole, state.segments.back().frame, kSecond / 4, 0.1, "the first device again");
    player.clean();
}

TEST(where_there_is_no_device_there_is_no_volume)
{
    DevicePlayer player(computer());
    DeviceTable table;
    table.rows = { rowOf("a", 0.5) };
    table.rows[0].later = 40;
    player.devices(table);
    player.settle();
    CHECK(player.state().known && player.state().volume == 0.5 && player.state().later == 40);
    player.world->serve(false);
    player.settle();
    const State state = player.state();
    CHECK(state.output.device.empty() && !state.known && state.volume == 0.0 && state.later == 0);
    player.volume(0.2); // for the one that was heard last
    player.settle();
    CHECK(!player.state().known && player.state().volume == 0.0);
    player.world->serve(true);
    player.settle();
    CHECK(player.state().known && player.state().volume == 0.2 && player.state().later == 40);
    player.clean();
}

TEST(a_mute_is_taken_off_only_once_the_softer_table_before_it_holds)
{
    const Bytes file = makeWav(Sound { 48000, 2, 16, std::vector<int32_t>(size_t(20 * kSecond), 16384) }); // half of full scale
    DevicePlayer player(computer());
    player.track(file, 1);
    player.send(Kind::Play);
    player.run(50);
    const auto loudest = [&player](size_t from) {
        const Numbers got = heardFrom(player.unit("a"));
        CHECK(got.size() > from);
        return *std::max_element(got.begin() + ptrdiff_t(from), got.end());
    };
    const auto played = [&player] { return heardFrom(player.unit("a")).size(); };
    player.mute(true);
    player.run(30);
    size_t from = played();
    for (const bool again : { false, true }) { // and somebody mutes it once more before the engine hears of any of it
        const Case at(again ? "muted again" : "not muted");
        DeviceTable table;
        table.rows = { rowOf("a", again ? 0.01 : 0.02) };
        player.world->hesitate(true); // the engine stands in the question which devices there are
        while (!player.world->asked())
            std::this_thread::yield();
        player.devices(table);
        player.mute(false);
        if (again)
            player.mute(true);
        for (int i = 0; i < 30; ++i) {
            while (!(player.world->calm() && player.engine.settled(true, false) && player.world->calm()))
                std::this_thread::yield();
            player.world->tick();
        }
        player.world->hesitate(false);
        player.run(40);
        CHECK(loudest(from) <= 0.01 + kClose);
        from = played() - 960;
        CHECK_SAME(loudest(from) > 0.0, !again);
        player.mute(true);
        player.run(30);
        from = played();
    }
    player.clean();
}

namespace {

// Memory in which somebody else gets a word in while the render thread asks how loud it may be at most.
class Interrupted final : public Output {
public:
    Planned likely(const Format &wish) override { return inner.likely(wish); }
    Reason open(const Format &wish, Planned &given) override { return inner.open(wish, given); }
    void start() override { inner.start(); }
    void stop() override { inner.stop(); }
    void close() override { inner.close(); }
    uint32_t wait() override { return inner.wait(); }
    void give(const void *frames, uint32_t count) override { inner.give(frames, count); }
    Moment heard(int64_t given) override { return inner.heard(given); }
    void wake() override { inner.wake(); }
    int64_t now() override { return inner.now(); }
    Reason route(const std::string &device) override { return inner.route(device); }
    void devices(std::shared_ptr<const DeviceTable> table) override { inner.devices(std::move(table)); }
    std::string device() override { return inner.device(); }
    OutputState state() override { return inner.state(); }
    double loudest() override
    {
        if (watch::role == watch::Role::Render && left.load() > 0 && left.fetch_sub(1) == 1) {
            stands.store(true);
            while (stands.load())
                std::this_thread::yield();
        }
        return 1.0;
    }

    MemoryOutput inner { Format { 48000, 2, 3, SampleType::F32, 32, false } };
    std::atomic<int> left { 0 };         // the question in which it stands until the other one has spoken
    std::atomic<bool> stands { false };
};

} // namespace

TEST(whoever_makes_it_softer_and_takes_the_mute_off_is_never_heard_at_the_level_before)
{
    const Bytes file = makeWav(Sound { 48000, 2, 16, std::vector<int32_t>(size_t(10 * kSecond), 16384) }); // half of full scale
    for (int at = 1; at <= 6; ++at) {
        const Case here("at question " + std::to_string(at));
        PlayerOf<Interrupted> player;
        const auto run = [&player](int periods) {
            for (int i = 0; i < periods; ++i) {
                while (!player.still())
                    std::this_thread::yield();
                player.output.inner.advance(480);
            }
        };
        player.track(file, 1);
        player.send(Kind::Play);
        run(20);
        player.mute(true);
        run(30);
        player.output.inner.taken();
        std::atomic<bool> isOver { false };
        player.output.left.store(at);
        std::thread somebody([&] {
            while (!player.output.stands.load() && !isOver.load())
                std::this_thread::yield();
            if (isOver.load())
                return;
            player.volume(0.01);
            player.mute(false);
            player.output.stands.store(false);
        });
        run(40);
        isOver.store(true);
        somebody.join();
        CHECK_SAME(player.output.left.load(), 0);
        const Bytes got = player.output.inner.taken();
        double most = 0.0;
        for (size_t i = 0; i < got.size() / 4; ++i)
            most = std::max(most, std::abs(valueAt(got, SampleType::F32, i)));
        CHECK(most <= 0.005 + kClose && std::abs(valueAt(got, SampleType::F32, got.size() / 4 - 1) - 0.005) <= kClose);
        CHECK_SAME(player.state().breaches, uint64_t(0));
    }
}

TEST(a_stream_on_another_device_than_was_planned_is_mixed_for_that_one)
{
    // The system changes its mind after any number of questions, and tells it only later. Each side of the second device plays the
    // other side's sound, so whatever was mixed for the first is found there.
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    const Numbers whole = numbersOf(song);
    Numbers turned(whole.size());
    for (size_t i = 0; i < whole.size(); ++i)
        turned[i] = whole[i ^ 1];
    for (int late = 0; late < 16; ++late) {
        const Case at("after " + std::to_string(late) + " questions");
        DevicePlayer player(computer());
        DeviceTable table;
        table.rows = { rowOf("a", 1.0), rowOf("b", 1.0) };
        table.rows[1].speakers.swapped = true;
        player.devices(table);
        player.track(makeWav(song), 1);
        player.settle();
        player.world->before = "a", player.world->late = late, player.world->standard = "b";
        player.send(Kind::Play);
        player.run(20);
        player.world->late = 0;
        player.world->prefer("b");
        player.run(60);
        const int64_t joint = player.state().segments.back().frame;
        CHECK(player.state().phase == Phase::Playing && player.state().output.device == "b");
        checkSong(heardFrom(player.unit("b")), kFade, turned, joint + kFade, kSecond / 4, "the second device");
        player.clean();
    }
}

TEST(another_device_during_a_pause_has_its_own_speakers_before_anybody_plays)
{
    const Sound song = makeLoud(48000, 2, 16, 6 * kSecond);
    for (const int ticks : { 20, 400 }) { // the device is still open, or was let go
        const Case at("after " + std::to_string(ticks) + " ticks");
        DevicePlayer player(computer());
        for (const char *id : { "a", "b" })
            player.unit(id).mix = { 48000, 6, usualLayout(6), SampleType::F32, 32, false };
        DeviceTable table;
        table.rows = { rowOf("a", 1.0), rowOf("b", 1.0) };
        table.rows[1].speakers.kind = Room::Kind::Stereo;
        table.rows[1].speakers.swapped = true;
        player.devices(table);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(50);
        CHECK_SAME(player.state().there, usualLayout(6));
        player.send(Kind::Pause);
        player.run(ticks);
        player.world->prefer("b");
        player.run(20);
        State state = player.state();
        CHECK(state.phase == Phase::Paused && state.output.device == "b" && state.there == usualLayout(2));
        player.send(Kind::Play);
        player.run(50);
        state = player.state();
        const int64_t joint = state.segments.back().frame;
        const Numbers got = heardFrom(player.unit("b")), whole = numbersOf(song);
        for (size_t i = size_t(kFade); i < size_t(kSecond / 4); ++i)
            CHECK(got[i * 6] == whole[(size_t(joint) + i) * 2 + 1] && got[i * 6 + 1] == whole[(size_t(joint) + i) * 2]);
        CHECK_SAME(player.unit("b").opened, 1u);
        player.clean();
    }
}

TEST(a_table_that_changes_other_rows_only_touches_nothing)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    DevicePlayer player(computer());
    DeviceTable table;
    table.rows = { rowOf("a", 1.0) };
    player.devices(table);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    player.run(50);
    const int asked = player.unit("a").asked;
    DeviceRow other = rowOf("b", 0.1);
    other.alone = other.raw = other.speakers.swapped = true, other.later = 300;
    table.rows.push_back(other);
    table.other = other;
    table.other.device.clear();
    table.other.alone = false; // of devices nobody knows it cannot be said
    player.devices(table);
    player.run(50);
    const Unit &a = player.unit("a");
    CHECK(a.opened == 1 && a.asked == asked && player.unit("b").asked == 0);
    checkSong(heardFrom(a), 0, numbersOf(song), 0, kSecond, "the song");
    CHECK(player.state().volume == 1.0 && player.state().later == 0 && player.state().pure);
    player.clean();
}

TEST(a_table_with_one_thing_wrong_is_refused_whole)
{
    DevicePlayer player(computer());
    DeviceTable good;
    good.rows = { rowOf("a", 0.5) };
    good.rows[0].later = 40;
    player.devices(good);
    std::vector<DeviceTable> wrong(9, good);
    for (DeviceTable &table : wrong)
        table.rows[0].volume = 0.9, table.rows[0].later = 10;
    wrong[0].rows.push_back(rowOf("b", 1.01));
    wrong[1].rows.push_back(rowOf("b", std::numeric_limits<double>::quiet_NaN()));
    wrong[2].rows.push_back(rowOf("", 1.0));
    wrong[3].rows.push_back(rowOf("a", 1.0));
    wrong[4].rows.push_back(rowOf("b", 1.0)), wrong[4].rows[1].later = -501;
    wrong[5].other.volume = -0.1;
    wrong[6].other.speakers.balance = 2.0;
    for (int i = 0; i < 64; ++i)
        wrong[7].rows.push_back(rowOf("device " + std::to_string(i), 1.0));
    wrong[8].other.alone = true; // every device that comes along would be taken from all other programs
    for (size_t i = 0; i < wrong.size(); ++i) {
        const Case at("table " + std::to_string(i));
        player.devices(wrong[i]);
        player.settle();
        const State state = player.state();
        const Result answer = answerOf(state, player.number);
        CHECK(answer.kind == Result::Kind::Refused && !answer.reason.text.empty());
        CHECK(state.volume == 0.5 && state.later == 40 && state.known); // what was, is
    }
}

TEST(a_table_before_anybody_has_pressed_play_opens_nothing)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    for (const bool door : { true, false }) { // a listener's way, and a run that nobody has agreed to
        const Case at(door ? "behind the door" : "without a consent");
        const auto world = computer();
        world->real = true;
        Road road = listenersRoad(pretended(world));
        const std::unique_ptr<DevicePlayer> made = door ? std::make_unique<DevicePlayer>(world, std::move(road)) : std::make_unique<DevicePlayer>(world);
        DevicePlayer &player = *made;
        DeviceTable table;
        table.rows = { rowOf("a", 0.3) };
        player.devices(table);
        player.track(makeWav(song), 1);
        player.run(10);
        CHECK_SAME(player.unit("a").asked + player.unit("b").asked, 0);
        CHECK(player.state().known && player.state().volume == 0.3 && !player.state().open);
        player.clean();
    }
}

TEST(a_device_heard_later_than_it_says_moves_the_clock_and_no_sound)
{
    const Sound song = makeLoud(48000, 2, 16, 6 * kSecond);
    for (const int later : { 200, -50 }) {
        const Case at(std::to_string(later) + " ms");
        DevicePlayer player(computer());
        player.ring(true);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        player.run(50);
        DeviceTable table;
        table.other.later = later;
        player.devices(table);
        player.run(50);
        const State state = player.state();
        const int64_t wanted = player.unit("a").place - later * 48;
        CHECK(std::abs(player.place() - wanted) <= 2);
        const View view(state.ring);
        CHECK(std::abs(view.header().place(player.output.now()) - wanted) <= 2);
        CHECK(state.later == later && state.pure && player.unit("a").opened == 1);
        checkSong(heardFrom(player.unit("a")), 0, numbersOf(song), 0, kSecond, "the song");
        player.clean();
    }
}

TEST(a_device_alone_needs_an_engine_that_was_made_with_that_leave)
{
    const Sound song = makeLoud(48000, 2, 16, 4 * kSecond);
    for (const bool leave : { false, true }) {
        const Case at(leave ? "with the leave" : "without it");
        const auto world = computer();
        world->real = true;
        DevicePlayer player(world, listenersRoad(pretended(world), leave));
        player.to("", true);
        player.track(makeWav(song), 1);
        player.press();
        player.send(Kind::Play);
        player.run(50);
        const State state = player.state();
        if (leave)
            CHECK(state.phase == Phase::Playing && state.output.alone && player.unit("a").setup.alone);
        else
            CHECK(state.phase == Phase::Paused && player.unit("a").opened == 0 && state.results.back().reason.text == noLeave().text);
        player.clean();
    }
}

TEST(a_system_is_told_who_plays_and_one_refusal_keeps_nothing_else_from_it)
{
    struct Plate final : Nameplate {
        std::string told, refused;
        bool take(const std::string &what, const std::string &text)
        {
            told += what + "=" + text + ";";
            return what != refused;
        }
        bool name(const std::string &text) override { return take("name", text); }
        bool icon(const std::string &text) override { return take("icon", text); }
        bool group(const std::string &text) override { return take("group", text); }
    };
    const Program program { "M\xC3\xBCsik", true, "C:/\xE9\x9F\xB3/app.exe,0", "{one}" };
    for (const char *const refused : { "", "name", "icon", "group" }) {
        const Case at(*refused ? std::string("without the ") + refused : std::string("all of it"));
        Plate plate;
        plate.refused = refused;
        CHECK_SAME(introduce(plate, program), !*refused);
        CHECK_SAME(plate.told, "name=" + program.name + ";icon=" + program.icon + ";group={one};");
    }
    Plate plate;
    CHECK(introduce(plate, { "", true }) && plate.told.empty());

    // And the state has a word for it, for the stream that there is now. It plays all the same.
    DevicePlayer player(computer());
    player.unit("a").named = false;
    player.track(makeWav(makeLoud(48000, 2, 16, 4 * kSecond)), 1);
    CHECK(player.state().output.naming.empty());
    player.send(Kind::Play);
    player.run(50);
    CHECK(player.state().phase == Phase::Playing && !player.state().output.naming.empty() && !player.state().output.trouble.failed());
    player.world->prefer("b");
    player.run(50);
    CHECK(player.state().output.device == "b" && player.state().output.naming.empty());
    player.clean();
}

TEST(memory_is_one_device_and_takes_the_table)
{
    const Sound song = makeLoud(48000, 2, 16, kSecond);
    for (const bool leave : { false, true }) {
        PlayerOf<MemoryOutput> player(Unit().mix, false, leave);
        DeviceTable table;
        table.rows = { rowOf("memory", 0.5) };
        table.rows[0].alone = true, table.rows[0].later = 7;
        player.devices(table);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        while (!player.still())
            std::this_thread::yield();
        const State state = player.state();
        CHECK(state.output.device == "memory" && state.output.ready && state.known && state.volume == 0.5 && state.later == 7);
        CHECK(state.open == leave && (leave || state.results.back().reason.text == noLeave().text));
    }
}
