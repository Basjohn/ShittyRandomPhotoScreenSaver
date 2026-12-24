// A host that never asks: it sleeps until the engine's event is set, reads the state once, and computes from it whatever it
// shows. It has to know all that can be known, and nobody may wake it for nothing.
#include <algorithm>
#include <string>
#include <vector>

#include "event_view.h"
#include "numbers.h"
#include "pretended.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000, kPeriod = 480;
using Phase = State::Phase;
const Format kStereo = stream(SampleType::F32);

Bytes song(double seconds, uint64_t seed = 7, uint32_t rate = 48000)
{
    return makeWav(makeLoud(rate, 2, 16, int64_t(seconds * rate), seed));
}

template <typename Of>
struct Host {
    explicit Host(Of &of) : player(of) { wake(); }

    // Everything has settled. If it was told so, it reads the state.
    void wake()
    {
        player.settle();
        if (!isSet(player.engine.event()))
            return;
        const bool settled = player.engine.settled(); // if not, one song waits for the disk and another is being unpacked
        known = player.state();
        ++woken;
        CHECK(!settled || !isSet(player.engine.event())); // whoever has read it sleeps again
    }
    // The track's frame it shows.
    int64_t place() const { return known.where(known.clock.at(player.output.now())).frame; }

    Of &player;
    State known;
    int woken = 0;
};

struct Listener : Host<Player> {
    using Host::Host;

    void run(int64_t frames)
    {
        for (; frames > 0; frames -= kPeriod) {
            player.run(kPeriod);
            wake();
        }
    }
};

} // namespace

TEST(a_song_that_simply_plays_wakes_nobody_and_neither_does_one_that_stands)
{
    Player player { kStereo };
    Listener host(player);
    player.track(song(60, 7, 44100), 1); // at another rate, so that the resampler and everything behind it is at work
    player.next(song(4), 2, 1);
    player.send(Kind::Play);
    host.run(2 * kSecond);
    CHECK(host.known.phase == Phase::Playing);
    const int begun = host.woken;
    host.run(56 * kSecond); // in between the next song is opened
    CHECK_SAME(host.woken, begun);
    CHECK_SAME(host.place(), int64_t(58) * 44100);

    host.run(3 * kSecond); // the join, a second and a half before now
    const int joined = host.woken - begun;
    CHECK(joined >= 1 && host.known.track == 2);
    CHECK_SAME(host.place(), kSecond);

    player.send(Kind::Pause);
    host.run(5 * kSecond);
    const int paused = host.woken - begun - joined;
    CHECK(host.known.phase == Phase::Paused && !host.known.open);
    const int stands = host.woken;
    const uint64_t wakes = player.state().wakes;
    host.run(600 * kSecond);
    CHECK_SAME(host.woken, stands);
    CHECK_SAME(player.state().wakes, wakes);
    player.clean();
    note("a host was woken " + std::to_string(begun) + " times by the beginning of a song, never in 56 s of it, "
         + std::to_string(joined) + " times by the join, " + std::to_string(paused) + " times by a pause, never in the ten minutes after");
}

TEST(whatever_happens_the_one_who_sleeps_until_then_knows_it)
{
    // A user with quick hands, on songs and disks of every kind. After each hundredth of a second the host is asked, not the
    // engine.
    int64_t asked = 0, changes = 0, stalls = 0, woken = 0;
    for (uint64_t listener = 0; listener < 6; ++listener) {
        const Case at("listener " + std::to_string(listener));
        const std::vector<Bytes> songs { song(1.5, 1), song(2, 2, 44100), song(3, 3, 96000), song(0.4, 4), makeWav(makeLoud(22050, 1, 16, 30000)) };
        Player player { listener % 2 ? kStereo : Format {} };
        Listener host(player);
        Random random(90 + listener);
        uint64_t id = 0, last = 0;
        Wishes wishes;
        for (int step = 0; step < 1500; ++step) {
            if (random.below(12) == 0) {
                ++changes;
                const Bytes &one = songs[size_t(random.below(5))];
                switch (random.below(12)) {
                case 0: player.track(one, last = ++id, random.below(2) ? 0 : random.below(20000)); break;
                case 1: player.next(one, id + 1, last), last = ++id; break;
                case 2: player.send(Kind::Pause); break;
                case 3: player.send(Kind::Seek, random.below(60000)); break;
                case 4: player.volume(random.unit()); break;
                case 5: player.mute(random.below(2) == 0); break;
                case 6: player.ring(random.below(2) == 0); break;
                case 7: player.send(Kind::Stop); break;
                case 8:
                    wishes.join = Join::Kind(random.below(3));
                    wishes.seconds = 0.5;
                    wishes.more = -6.0 * random.unit();
                    wishes.equalizer.sliders.assign(random.below(2) ? 10 : 0, 3.0);
                    player.sound(wishes);
                    break;
                case 9:
                    if (player.gate)
                        player.gate->release(UINT64_MAX); // the player waits for one disk at a time
                    player.gatedTrack(one, last = ++id, uint64_t(random.below(int(one.size()))));
                    break;
                default: player.send(Kind::Play); break;
                }
            }
            if (player.gate && random.below(200) == 0)
                player.gate->release(UINT64_MAX);
            host.run(kPeriod);
            if (!player.engine.settled())
                continue; // something can happen right now
            host.wake();
            State is = player.state();
            is.pure = host.known.pure; // told only once it has lasted (below)
            CHECK(!is.isNews(host.known));
            CHECK(std::abs(is.where(is.clock.at(player.output.now())).frame - host.place()) <= int64_t(is.format.rate) / 100 + 1);
            ++asked;
        }
        CHECK_SAME(player.state().breaches, uint64_t(0));
        stalls += int64_t(player.state().stalls);
        woken += host.woken;
    }
    CHECK(changes > 400 && stalls > 0 && asked > 2000);
    note(std::to_string(changes) + " wishes and " + std::to_string(stalls) + " waits for a disk in " + std::to_string(asked)
         + " hundredths of a second woke the host " + std::to_string(woken) + " times, and it always knew all there was to know");
}

TEST(what_happens_by_itself_is_told_too)
{
    std::vector<Mark> marks;
    const Bytes file = makeFlac(makeLoud(48000, 2, 16, 8 * kSecond), marks);
    const Bytes broken = destroyed(file, marks[60].at + 40, marks[61].at);
    Player player; // takes every track as it is, so that its numbers can be the file's own
    Listener host(player);
    player.track(broken, 1);
    player.send(Kind::Play);
    bool early = false; // a damaged place is told in the very moment in which it is found, long before it is heard
    for (int i = 0; i < 200; ++i) {
        host.run(kPeriod);
        CHECK(host.known.gaps == player.state().gaps);
        early = early || !host.known.gaps.empty();
    }
    CHECK(early && host.known.gaps[0].frame > host.place() + 2 * kSecond);
    host.run(kSecond * 3 / 2);
    CHECK(host.known.pure);
    player.volume(0.5);
    host.run(2 * kSecond);
    CHECK(!host.known.pure);
    player.volume(1.0);
    host.run(kSecond / 2);
    CHECK(!host.known.pure); // it could change with every sample that is too loud: only what lasts is told
    host.run(kSecond);
    CHECK(host.known.pure);
    host.run(2 * kSecond);
    CHECK(host.known.phase == Phase::Ended);

    // A disk that comes too late: the place stands with the sound, and goes on with it.
    const Bytes slow = song(6);
    player.gatedTrack(slow, 2, 300000);
    host.run(3 * kSecond);
    CHECK_SAME(host.known.segments.back().rate, 0u);
    const int64_t stands = host.place();
    host.run(kSecond);
    CHECK_SAME(host.place(), stands);
    player.gate->release(UINT64_MAX);
    host.run(kSecond);
    CHECK(host.place() > stands + kSecond / 2);
    CHECK_SAME(host.place(), player.state().where(player.state().clock.at(player.output.now())).frame);
}

TEST(what_nobody_reads_is_told_once)
{
    Player player { kStereo };
    player.settle();
    const uint64_t before = player.state().news;
    CHECK(!isSet(player.engine.event()));
    for (int i = 0; i < 20; ++i) {
        player.volume(0.05 * i);
        player.settle();
        CHECK(isSet(player.engine.event()));
    }
    const State state = player.state();
    CHECK_SAME(state.news, before + 1);
    CHECK_SAME(state.volume, 0.05 * 19);
    CHECK(!isSet(player.engine.event()));
    player.volume(0.05 * 19); // done as well, and so there is an answer to it
    player.settle();
    CHECK(isSet(player.engine.event()));
}

TEST(on_a_real_clock_the_one_who_sleeps_shows_the_right_place)
{
    double furthest = 0;
    int most = 0;
    for (const bool alone : { false, true }) {
        const Case at(alone ? "alone, too slow" : "shared, too fast");
        auto world = std::make_shared<World>();
        world->units["a"].name = "Headphones";
        world->units["b"].name = "Loudspeakers";
        world->standard = "a";
        DevicePlayer player(world);
        Unit &a = player.unit("a");
        a.fast = alone ? -0.0003 : 0.0003;
        a.jitter = 0.002;
        a.latency = 1200;
        Host<DevicePlayer> host(player);
        const auto run = [&](int ticks) {
            for (int i = 0; i < ticks; ++i) {
                player.run(1);
                host.wake();
                if (a.there && a.place > 2 * kSecond)
                    furthest = std::max(furthest, std::abs(double(host.place() - a.place)));
            }
        };
        player.to("", alone);
        player.track(song(110), 1);
        player.send(Kind::Play);
        run(300);
        const int begun = host.woken;
        run(9000);
        most = std::max(most, host.woken - begun);

        // The computer is too busy for a moment: what was computed before is wrong from then on.
        const int64_t dry = a.dry;
        const double was = furthest;
        a.asleep = 10;
        run(20); // in this time nobody can be told of it
        furthest = 0;
        run(200);
        CHECK(a.dry > dry);
        CHECK(furthest < 0.012 * double(kSecond));
        furthest = was;

        player.world->plug("a", false);
        host.wake();
        CHECK(host.known.phase == Phase::Paused);
        player.run(5);
        host.wake();
        const Result &why = host.known.results.back();
        CHECK(why.kind == Result::Kind::OutputFailed && !why.reason.text.empty() && !host.known.output.ready);
        player.world->plug("a", true); // nobody has asked for anything, and yet something can be shown
        host.wake();
        CHECK(host.known.output.ready);
        player.clean();
    }
    CHECK(furthest < 0.012 * double(kSecond));
    CHECK(most <= 3);
    note("computed from what was told last, the place is within " + std::to_string(furthest / 48.0)
         + " ms of the pretended ear; at most " + std::to_string(most) + " wake-ups in a minute and a half");
}
