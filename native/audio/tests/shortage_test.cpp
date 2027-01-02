// What becomes of the engine when there is no memory left: at every single place where one of its threads takes some, and for
// long.
#include <new>

#include "../src/io/shared_memory.h"
#include "player.h"
#include "pretended.h"

using namespace srpss_audio;
using namespace test;
using Role = watch::Role;
using Phase = State::Phase;

namespace {

constexpr int64_t kSecond = 48000;
constexpr size_t kFrame = 4; // 16 bit stereo

// As long as it lives there is no memory for the threads of this kind, `times` times and after the first `spared` times.
class Shortage {
public:
    explicit Shortage(Role of, uint64_t spared = 0, uint64_t times = UINT64_MAX / 2)
    {
        watch::shortage.asked = 0;
        watch::shortage.begins = spared;
        watch::shortage.ends = spared + times;
        watch::shortage.of = of;
    }
    ~Shortage() { watch::shortage.of = Role::Other; }
    Shortage(const Shortage &) = delete;
    Shortage &operator=(const Shortage &) = delete;
    bool struck() const { return watch::shortage.asked.load() > watch::shortage.begins.load(); }
};

// The build with a memory checker brings its own way to take memory, and there is always enough.
bool isNeverShort() { return effort() > 100; }

// Once for every place where such a thread takes memory: there it gets none. `round` says whether it has come to that.
template <typename Round>
void atEveryPlace(const Round &round)
{
    for (uint64_t spared = 0;; ++spared) {
        const Case at("after " + std::to_string(spared) + " times");
        if (round(spared))
            continue;
        note(std::to_string(spared) + " places");
        CHECK(spared > 0 || isNeverShort());
        return;
    }
}

Sound song(double seconds, uint64_t seed = 1, uint32_t rate = 48000)
{
    return makeLoud(rate, 2, 16, int64_t(seconds * double(rate)), seed);
}

// A slowly rising sound: each number says where it is heard, and every crack is far above its own steps.
int slopeAt(int64_t frame) { return 4000 + int(frame / 10); }
Sound slope(double seconds)
{
    Sound sound { 48000, 2, 16, {} };
    for (int64_t i = 0; i < int64_t(seconds * double(kSecond)); ++i)
        sound.samples.insert(sound.samples.end(), 2, slopeAt(i));
    return sound;
}

int valueOf(const Bytes &data, size_t frame)
{
    int16_t value = 0;
    std::memcpy(&value, data.data() + frame * kFrame, 2);
    return value;
}

// Nothing in it changes faster than in a fade of 10 ms from full scale.
void checkSmooth(const Bytes &got)
{
    for (size_t i = 1; i < got.size() / kFrame; ++i)
        if (std::abs(valueOf(got, i) - valueOf(got, i - 1)) > 32768 / 480 + 3)
            fail("the sound", 0, "cracks at frame " + std::to_string(i));
}

int64_t placeOf(Player &player)
{
    const State now = player.state();
    return now.where(now.clock.at(player.output.now())).frame;
}

size_t count(const State &state, Result::Kind kind, uint64_t of = 0)
{
    return size_t(std::count_if(state.results.begin(), state.results.end(),
                                [&](const Result &one) { return one.kind == kind && (of == 0 || one.of == of); }));
}

// Each command has one answer, in their order, and whatever failed says why.
template <typename Out>
void checkAnswers(PlayerOf<Out> &player)
{
    const State state = player.state();
    uint64_t answered = 0;
    for (const Result &result : state.results) {
        if (result.kind == Result::Kind::Done || result.kind == Result::Kind::Refused)
            CHECK_SAME(result.of, ++answered);
        if (result.kind == Result::Kind::Refused || result.kind == Result::Kind::TrackFailed)
            CHECK(result.reason.failed() && !result.reason.text.empty());
    }
    CHECK_SAME(answered, player.number);
}

// Whatever a shortage of one moment has cost while somebody did all that can be done with a player: nobody waits for ever,
// every command has its answer, no end is told twice, and what is wanted afterwards is played as if nothing had been.
void proveEveryPlace(Role role)
{
    const Sound good = song(1, 3), another = makeLoud(44100, 1, 16, 44100, 2); // which needs another stream
    const Bytes first = makeWav(song(0.5)), other = makeWav(another), file = makeWav(good);
    Reason why;
    const auto neighbour = SharedMemory::make(4096, why); // another player's
    CHECK(neighbour != nullptr);
    atEveryPlace([&](uint64_t spared) {
        Player player;
        bool struck = false;
        {
            const Shortage shortage(role, spared, 1);
            player.track(first, 1);
            player.send(Kind::Play);
            player.run(2400);
            player.next(other, 2, 1);
            player.ring(true);
            player.run(2400);
            player.send(Kind::Seek, 21600);
            player.run(9600); // the first one ends, and the other needs another stream
            if (const State state = player.state(); state.track == 2 && state.phase == Phase::Playing) {
                CHECK_SAME(state.given.rate, 44100u);
                const int64_t place = placeOf(player);
                checkBytes(player.run(441), slice(another.stored(), 2, place, 441), 2, "in the other stream");
            }
            player.sound({ Leveling::Track, 3.0, Join::Kind::Gapless, 0.0, { { 3, 0, 0, 0, 0, 0, 0, 0, 0, 3 }, {}, {} }, true });
            player.run(2400);
            player.send(Kind::Pause);
            player.run(2400);
            player.jump(2);
            player.send(Kind::Play);
            player.run(2400);
            player.ring(false);
            player.send(Kind::Stop);
            player.run(2400);
            struck = shortage.struck();
        }
        player.send(Kind::Stop);
        player.run(2400);
        player.sound({});
        player.ring(false);
        player.track(file, 9);
        player.send(Kind::Play);
        checkBytes(player.run(4800), slice(good.stored(), kFrame, 0, 4800), kFrame, "afterwards");
        const State state = player.state();
        CHECK(state.phase == Phase::Playing && state.track == 9);
        CHECK_SAME(count(state, Result::Kind::OutputFailed), size_t(0)); // it was over before the last try
        checkAnswers(player);
        if (role != Role::Decoder) // a song whose decoder had none has ended, and the jump begins it again
            for (const uint64_t track : { 1, 2 })
                CHECK(count(state, Result::Kind::TrackEnded, track) + count(state, Result::Kind::TrackFailed, track) <= 1);
        player.clean();
        return struck;
    });
}

// A file on a crowded computer: there is never memory for more of it than is wanted now.
class CrowdedReader final : public Reader {
public:
    CrowdedReader(const Bytes &data, std::shared_ptr<std::atomic<int>> tries) : inner_(data), tries_(std::move(tries)) { }
    uint64_t size() const override { return inner_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override { return inner_.read(at, to, n); }
    bool readAhead() override
    {
        ++*tries_;
        throw std::bad_alloc();
    }

private:
    MemoryReader inner_;
    const std::shared_ptr<std::atomic<int>> tries_;
};

} // namespace

TEST(no_place_where_the_control_thread_gets_no_memory_ends_the_engine) { proveEveryPlace(Role::Control); }

TEST(no_place_where_the_mixer_gets_no_memory_ends_the_engine) { proveEveryPlace(Role::Mixer); }

TEST(no_place_where_a_decoder_gets_no_memory_ends_the_engine) { proveEveryPlace(Role::Decoder); }

TEST(no_place_where_there_is_no_memory_for_a_device_ends_the_engine)
{
    const Bytes file = makeWav(Sound { 48000, 2, 16, std::vector<int32_t>(size_t(10 * kSecond), 16384) }); // half of full scale
    atEveryPlace([&](uint64_t spared) {
        auto world = std::make_shared<World>();
        world->units["a"].name = "Headphones with a name that is not short";
        world->units["b"].name = "Loudspeakers with a name that is not short";
        world->units["c"].there = false;
        world->standard = "a";
        DevicePlayer player(world);
        bool struck = false;
        {
            const Shortage shortage(Role::Control, spared, 1);
            player.track(file, 1);
            player.send(Kind::Play);
            player.run(5);
            player.to("b", true);
            player.run(10);
            world->plug("b", false); // so it pauses
            player.run(10);
            player.to("");
            player.send(Kind::Play);
            player.run(10);
            world->remix("a", { 44100, 2, 3, SampleType::F32, 32, false });
            player.run(10);
            world->plug("c", true); // nobody plays on it, so it is only looked at
            player.run(10);
            const State state = player.state();
            CHECK_SAME(state.output.name, world->units["a"].name);
            CHECK_SAME(state.output.devices.size(), size_t(2));
            struck = shortage.struck();
        }
        player.to("a");
        player.track(file, 2);
        player.send(Kind::Play);
        player.run(20);
        const std::vector<double> got = heardFrom(player.unit("a"));
        CHECK(got.size() > 2000);
        for (size_t i = got.size() - 400; i < got.size(); ++i)
            CHECK(std::abs(got[i] - 0.5) < 1e-4);
        CHECK(player.state().phase == Phase::Playing);
        checkAnswers(player);
        player.clean();
        return struck;
    });
}

TEST(a_device_that_is_plugged_in_while_there_is_no_memory_is_seen_a_moment_later)
{
    const Bytes file = makeWav(song(10));
    atEveryPlace([&](uint64_t spared) {
        auto world = std::make_shared<World>();
        world->units["a"].name = "Headphones with a name that is not short";
        world->units["c"].name = "Loudspeakers with a name that is not short";
        world->units["c"].there = false;
        world->standard = "a";
        DevicePlayer player(world);
        player.track(file, 1);
        player.send(Kind::Play);
        player.run(10);
        CHECK_SAME(player.state().output.devices.size(), size_t(1));
        bool struck = false;
        {
            const Shortage shortage(Role::Control, spared, 1); // from here on: nothing else asks for memory before the look
            world->plug("c", true);
            player.run(10);
            CHECK_SAME(player.state().output.devices.size(), size_t(2));
            struck = shortage.struck();
        }
        player.clean();
        return struck;
    });
}

TEST(a_moment_without_memory_while_the_next_song_is_prepared_is_not_heard)
{
    const Sound one = song(0.8), two = song(1, 2); // more than is mixed ahead
    const Bytes all = joined(one.stored(), two.stored()), first = makeWav(one), second = makeWav(two);
    atEveryPlace([&](uint64_t spared) {
        Player player;
        player.track(first, 1);
        player.send(Kind::Play);
        Bytes got = player.run(2400);
        bool struck = false;
        {
            const Shortage shortage(Role::Control, spared, 1);
            player.next(second, 2, 1, true);
            got = joined(std::move(got), player.run(40800));
            struck = shortage.struck();
        }
        const State state = player.state();
        if (count(state, Result::Kind::Refused) == 0) { // else nothing follows, and it is said
            checkBytes(got, slice(all, kFrame, 0, 43200), kFrame, "both");
            CHECK(state.phase == Phase::Playing && state.track == 2);
        } else {
            checkBytes(slice(got, kFrame, 0, one.frames()), one.stored(), kFrame, "the first one");
        }
        CHECK(ended(state) == std::vector<uint64_t> { 1 });
        checkAnswers(player);
        player.clean();
        return struck;
    });
}

TEST(a_moment_without_memory_for_the_mixer_costs_a_fade_at_most)
{
    const Bytes file = makeWav(slope(3));
    atEveryPlace([&](uint64_t spared) {
        Player player;
        Bytes got;
        bool struck = false;
        {
            const Shortage shortage(Role::Mixer, spared, 1);
            player.track(file, 1);
            player.send(Kind::Play);
            got = player.run(4800);
            player.next(file, 2, 1);
            got = joined(std::move(got), player.run(4800));
            player.send(Kind::Seek, 2 * kSecond);
            got = joined(std::move(got), player.run(4800));
            struck = shortage.struck();
        }
        const int64_t place = placeOf(player);
        const Bytes last = player.run(2400);
        got = joined(std::move(got), last);
        checkSmooth(got);
        CHECK(place > 2 * kSecond && place <= 2 * kSecond + 4800);
        CHECK(std::abs(valueOf(last, 2399) - slopeAt(place + 2399)) <= 1);
        const State state = player.state();
        CHECK(state.phase == Phase::Playing);
        CHECK_SAME(count(state, Result::Kind::Done), size_t(player.number));
        CHECK_SAME(state.results.size(), size_t(player.number));
        player.clean();
        return struck;
    });
}

TEST(without_memory_for_long_the_music_pauses_says_so_once_and_keeps_its_place)
{
    if (isNeverShort())
        return;
    const Bytes file = makeWav(slope(5));
    for (const Role role : { Role::Control, Role::Mixer }) {
        const Case at(role == Role::Control ? "the control thread" : "the mixer");
        Player player;
        player.track(file, 1);
        player.send(Kind::Play);
        Bytes got = player.run(kSecond / 2);
        const auto isTold = [&](size_t times) {
            const State state = player.state();
            CHECK(state.phase == Phase::Paused);
            CHECK_SAME(count(state, Result::Kind::OutputFailed, 1), times);
            const Result &last = state.results.back();
            CHECK(last.kind == Result::Kind::OutputFailed && last.reason.fault == Fault::Device && !last.reason.text.empty());
        };
        {
            const Shortage shortage(role);
            const uint64_t news = player.state().news;
            player.send(Kind::Seek, 2 * kSecond);
            player.settle();
            CHECK(player.state().news > news); // whoever sleeps until there is news is woken
            got = joined(std::move(got), player.run(kSecond));
            isTold(1);
            CHECK_SAME(valueOf(got, got.size() / kFrame - 1), 0);
            player.send(Kind::Play); // nevertheless
            got = joined(std::move(got), player.run(kSecond / 10));
            isTold(2);
        }
        player.send(Kind::Play);
        got = joined(std::move(got), player.run(kSecond));
        checkSmooth(got);
        CHECK(player.state().phase == Phase::Playing);
        const int64_t place = placeOf(player);
        CHECK(place > 2 * kSecond + kSecond / 2 && place <= 3 * kSecond);
        CHECK(std::abs(valueOf(got, got.size() / kFrame - 1) - slopeAt(place - 1)) <= 1);
        checkAnswers(player);
        player.clean();
    }
}

TEST(the_end_of_a_song_is_told_once_although_there_is_no_memory_for_the_next_one)
{
    if (isNeverShort())
        return;
    const Bytes first = makeWav(song(0.3)), second = makeWav(song(1, 2));
    for (uint64_t spared = 0;; ++spared) { // until there is just enough to take the command, and none to open the song
        const Case at("after " + std::to_string(spared) + " times");
        Player player;
        player.track(first, 1);
        player.send(Kind::Play);
        player.run(2400);
        {
            const Shortage shortage(Role::Control, spared);
            player.next(second, 2, 1);
            player.settle();
            if (player.state().results.back().kind == Result::Kind::Refused)
                continue;
            CHECK(shortage.struck());
            player.run(kSecond / 2);
        }
        State state = player.state();
        CHECK(state.phase == Phase::Paused && state.next == 2);
        CHECK_SAME(count(state, Result::Kind::TrackEnded, 1), size_t(0)); // there is no memory to go on from it
        player.send(Kind::Play);
        player.run(2400);
        state = player.state();
        CHECK(state.phase == Phase::Playing && state.track == 2);
        CHECK_SAME(count(state, Result::Kind::TrackEnded, 1), size_t(1));
        checkAnswers(player);
        player.clean();
        return;
    }
}

TEST(a_command_without_memory_is_refused_and_changes_nothing)
{
    if (isNeverShort())
        return;
    const Sound one = song(1), two = song(1, 2);
    const Bytes first = makeWav(one), second = makeWav(two);
    Player player;
    player.track(first, 1);
    player.next(second, 2, 1, true);
    player.send(Kind::Play);
    Bytes got = player.run(2400);
    const State before = player.state();
    {
        const Shortage shortage(Role::Control);
        player.track(second, 3);
        player.next(second, 4, 1);
        player.sound({ Leveling::Track, -3.0, Join::Kind::Gapless, 0.0, { { 3, 0, 0, 0, 0, 0, 0, 0, 0, 3 }, {}, {} } });
        player.ring(true);
        got = joined(std::move(got), player.run(4800));
        const State now = player.state();
        CHECK_SAME(count(now, Result::Kind::Refused), size_t(4));
        for (size_t i = now.results.size() - 4; i < now.results.size(); ++i)
            CHECK(now.results[i].reason.fault == Fault::Device);
        CHECK(now.phase == Phase::Playing && now.track == 1 && now.next == 2);
        CHECK(now.wishes == before.wishes && !now.equalized && now.ring.empty());
    }
    got = joined(std::move(got), player.run(kSecond));
    checkBytes(got, slice(joined(one.stored(), two.stored()), kFrame, 0, kSecond + 7200), kFrame, "both");
    checkAnswers(player);
    player.clean();
}

TEST(a_mixer_without_memory_lets_what_it_has_made_end_in_a_fade)
{
    if (isNeverShort())
        return;
    const Bytes file = makeWav(slope(5));
    MemoryOutput output;
    Bell bell, control;
    Render render(output, bell, control);
    const auto deck = std::make_shared<Deck>(std::make_shared<Song>(1, Player::reading(file)), 0, bell, control);
    while (!deck->ready())
        std::this_thread::yield();
    Mixer mixer(render, bell, control);
    const struct End { // before the mixer goes, whose takes it reads
        ~End() { render.end(); }
        Render &render;
    } end { render };
    const Format format = deck->format();
    const auto row = [&](double level) { return std::vector<Cue> { { deck, nullptr, SpeakerMap(format, format), level, {}, {} } }; };
    const uint32_t plan = mixer.plan({ row(1.0), {}, 0, true, format });
    while (mixer.ready() != plan)
        std::this_thread::yield();
    Planned given;
    CHECK(!output.open(format, given).failed());
    render.want(Want::Play);
    render.start(given.format, 1);
    output.start();
    const auto run = [&](int periods) {
        for (int i = 0; i < periods; ++i) {
            while (!(bell.quiet() && render.quiet() && deck->quiet()))
                std::this_thread::yield();
            output.advance(480);
        }
        return output.taken();
    };
    Bytes got = run(20);
    CHECK_SAME(mixer.lacked(), 0u);
    {
        const Shortage shortage(Role::Mixer);
        mixer.change(row(0.5), {});
        got = joined(std::move(got), run(100));
        CHECK_SAME(mixer.lacked(), plan);
    }
    checkSmooth(got);
    CHECK(std::abs(valueOf(got, 480 * 40) - slopeAt(480 * 40)) <= 1); // what was mixed is heard
    CHECK_SAME(valueOf(got, 480 * 100), 0);
    CHECK_SAME(render.late(), uint64_t(0));
    const uint32_t next = mixer.plan({ row(1.0), {}, 0, false, format }); // and with memory it goes on
    while (mixer.ready() != next)
        std::this_thread::yield();
    got = run(20);
    CHECK(std::abs(valueOf(got, 480 * 18) - slopeAt(480 * 18)) < 480);
    CHECK_SAME(mixer.lacked(), plan);
}

TEST(a_song_plays_although_there_is_no_memory_to_read_ahead)
{
    const Sound sound = song(6);
    const Bytes file = makeWav(sound);
    const auto tries = std::make_shared<std::atomic<int>>(0);
    Player player;
    const auto open = [file, tries](const std::atomic<bool> &, Reason &) { return std::make_unique<CrowdedReader>(file, tries); };
    player.engine.command({ ++player.number, Kind::Track, 1, 0, open, 1.0, false, {} });
    player.send(Kind::Play);
    checkBytes(player.run(6 * kSecond), sound.stored(), kFrame, "the song");
    const State state = player.state();
    CHECK(state.phase == Phase::Ended);
    CHECK(state.results.back().kind == Result::Kind::TrackEnded && !state.results.back().reason.failed());
    const Case at("tried " + std::to_string(tries->load()) + " times");
    CHECK(tries->load() > 0 && tries->load() < 3000); // when something has changed, and not again and again
    player.clean();
}
