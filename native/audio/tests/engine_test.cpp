// The engine from command to finished sound, played into memory on a clock the test moves.
#include <chrono>
#include <limits>
#include <thread>

#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

int sampleAt(const Bytes &data, int64_t frame, int channels, int channel)
{
    int16_t value = 0;
    std::memcpy(&value, data.data() + size_t(frame * channels + channel) * 2, 2);
    return value;
}

// 16 bit stereo at 48 kHz, where the tests need no other: a second is 48000 frames of 4 bytes.
constexpr int64_t kSecond = 48000, kFade = 1440, kEdge = 480;
constexpr size_t kFrame = 4;

Sound song(double seconds, uint64_t seed = 1) { return makeLoud(48000, 2, 16, int64_t(seconds * double(kSecond)), seed); }

void checkSilence(const Bytes &data, const char *what)
{
    if (std::any_of(data.begin(), data.end(), [](uint8_t byte) { return byte != 0; }))
        fail(what, 0, "is not silent");
}

// How far a 16 bit number may be from the true one where a fade has altered it: half a step of rounding and one of dither.
constexpr double kNear = 1.5;

// `got` is the song from `frame` on, at a level that moves in a straight line from `from` to `to`.
void checkFade(const Bytes &got, const Bytes &whole, int64_t frame, int64_t length, double from, double to)
{
    CHECK(int64_t(got.size() / kFrame) >= length);
    for (int64_t i = 0; i < length; ++i)
        for (int c = 0; c < 2; ++c) {
            const double level = from + (to - from) * double(i) / double(length);
            const double wanted = sampleAt(whole, frame + i, 2, c) * level;
            if (!(std::abs(wanted - sampleAt(got, i, 2, c)) <= kNear))
                fail("fade", 0, "is wrong at frame " + std::to_string(i));
        }
}

} // namespace

TEST(played_untouched_every_number_comes_out_as_it_went_in)
{
    for (const uint32_t bits : { 8u, 12u, 16u, 20u, 24u, 32u })
        for (const auto &[rate, channels] : { std::pair { 44100u, 2u }, std::pair { 192000u, 1u }, std::pair { 48000u, 6u } }) {
            const Case at(std::to_string(bits) + " bit, " + std::to_string(rate) + " Hz, " + std::to_string(channels) + " channels");
            const Sound sound = makeSound(rate, channels, bits, rate * 6 / 5 + 13);
            Player player;
            player.track(makeWav(sound), 5);
            player.send(Kind::Play);
            const int64_t silence = rate / 2;
            const Bytes got = player.run(sound.frames() + silence);
            CHECK(player.output.format() == player.state().format);
            CHECK_SAME(player.output.format().bits, bits <= 8 ? 8 : (bits + 7) / 8 * 8);
            const size_t frame = sound.format().frameBytes();
            checkBytes(got, joined(sound.stored(), Bytes(size_t(silence) * frame)), frame, "the output");
            const State state = player.state();
            CHECK(state.phase == State::Phase::Ended);
            CHECK_SAME(state.results.size(), size_t(3));
            CHECK(state.results.back().kind == Result::Kind::TrackEnded && !state.results.back().reason.failed());
            CHECK_SAME(state.results.back().of, uint64_t(5));
            CHECK_SAME(state.stalls, uint64_t(0));
            CHECK(state.pure);
            player.clean();
        }
}

TEST(a_song_longer_than_every_buffer_stays_exact)
{
    const Sound sound = song(13.7);
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    checkBytes(player.run(sound.frames()), sound.stored(), kFrame, "the output");
    player.clean();
}

TEST(a_track_can_begin_in_its_middle)
{
    const Sound sound = song(4);
    Player player;
    player.track(makeWav(sound), 1, 100001);
    player.send(Kind::Play);
    const Bytes got = player.run(kSecond);
    checkBytes(slice(got, kFrame, kFade, kSecond), slice(sound.stored(), kFrame, 100001 + kFade, kSecond - kFade), kFrame,
               "behind the fade");
    player.clean();
}

TEST(a_seek_is_heard_at_once_fades_over_and_lands_on_the_very_frame)
{
    const Sound sound = song(8);
    const Bytes whole = sound.stored();
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    int64_t was = kSecond, sounded = kSecond; // the track's frame and the sound's
    for (const int64_t place : { int64_t(300123), int64_t(7), int64_t(200000), int64_t(200001) }) {
        const Case at("to " + std::to_string(place));
        player.send(Kind::Seek, place);
        const Bytes got = player.run(kSecond / 2);
        const int64_t begins = player.begins(1, place).sound - sounded;
        CHECK(begins >= 0 && begins <= kSecond * 60 / 1000);
        checkBytes(slice(got, kFrame, 0, begins), slice(whole, kFrame, was, begins), kFrame, "until then");
        for (int64_t i = 0; i < kFade; ++i)
            for (int c = 0; c < 2; ++c) {
                const double level = double(i) / double(kFade);
                const double wanted = sampleAt(whole, was + begins + i, 2, c) * (1 - level) + sampleAt(whole, place + i, 2, c) * level;
                CHECK(std::abs(wanted - sampleAt(got, begins + i, 2, c)) <= kNear);
            }
        const int64_t rest = kSecond / 2 - begins - kFade;
        checkBytes(slice(got, kFrame, begins + kFade, rest), slice(whole, kFrame, place + kFade, rest), kFrame, "behind the fade");
        was = place + kSecond / 2 - begins;
        sounded += kSecond / 2;
        CHECK_SAME(player.state().where(sounded).frame, was);
    }
    CHECK_SAME(player.output.opened(), 1u);
    player.clean();
}

TEST(a_pause_fades_stands_and_goes_on_without_a_missing_frame)
{
    const Sound sound = song(6);
    const Bytes whole = sound.stored();
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    player.send(Kind::Pause);
    Bytes got = player.run(kSecond / 2);
    checkFade(got, whole, kSecond, kFade, 1, 0);
    checkSilence(slice(got, kFrame, kFade, kSecond), "the pause");
    CHECK(player.state().phase == State::Phase::Paused);
    CHECK_SAME(player.state().where(player.state().clock.at(player.output.now())).frame, kSecond + kFade);

    player.send(Kind::Play);
    got = player.run(kSecond / 2);
    checkFade(got, whole, kSecond + kFade, kFade, 0, 1);
    checkBytes(slice(got, kFrame, kFade, kSecond), slice(whole, kFrame, kSecond + 2 * kFade, kSecond / 2 - kFade), kFrame,
               "going on");
    CHECK_SAME(player.output.opened(), 1u); // within three seconds the output never stopped

    // Paused and played again in the middle of the fade: it turns round where it is.
    player.send(Kind::Pause);
    player.run(kEdge);
    player.send(Kind::Play);
    got = player.run(kSecond / 4);
    const int64_t place = kSecond + kFade + kSecond / 2 + kEdge;
    checkFade(got, whole, place, kEdge, 2.0 / 3.0, 1);
    checkBytes(slice(got, kFrame, kEdge, kSecond), slice(whole, kFrame, place + kEdge, kSecond / 4 - kEdge), kFrame, "after it");
    player.clean();
}

TEST(a_long_pause_lets_the_output_go_and_nothing_wakes)
{
    const Sound sound = song(9);
    const Bytes whole = sound.stored();
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    player.send(Kind::Pause);
    player.run(kSecond * 29 / 10);
    CHECK(player.output.running()); // a quick "go on" needs no new stream
    player.run(kSecond / 5);
    CHECK(!player.output.running());
    CHECK(!player.state().open);

    const uint64_t wakes = player.state().wakes;
    std::this_thread::sleep_for(std::chrono::milliseconds(400));
    CHECK_SAME(player.state().wakes, wakes);
    player.output.advance(uint32_t(kSecond)); // time goes by for the output too
    CHECK_SAME(player.state().wakes, wakes);

    player.send(Kind::Play);
    const Bytes got = player.run(kSecond / 2);
    CHECK_SAME(player.output.opened(), 2u);
    checkFade(got, whole, kSecond + kFade, kFade, 0, 1);
    checkBytes(slice(got, kFrame, kFade, kSecond), slice(whole, kFrame, kSecond + 2 * kFade, kSecond / 2 - kFade), kFrame,
               "going on");
    CHECK_SAME(player.state().clock.stream, 2u);
    player.clean();
}

TEST(a_seek_while_paused_is_silent_and_play_starts_there)
{
    const Sound sound = song(6);
    const Bytes whole = sound.stored();
    for (const bool released : { false, true })
        for (const int64_t place : { int64_t(123456), int64_t(0) }) {
            const Case at((released ? "output let go, to " : "output running, to ") + std::to_string(place));
            Player player;
            player.track(makeWav(sound), 1);
            player.send(Kind::Play);
            player.run(kSecond);
            player.send(Kind::Pause);
            player.run(released ? 4 * kSecond : kSecond / 10);
            CHECK_SAME(player.output.running(), !released);
            player.send(Kind::Seek, place);
            checkSilence(player.run(kSecond / 10), "the seek");
            CHECK_SAME(player.state().where(player.state().clock.at(player.output.now())).frame, place);
            player.send(Kind::Play);
            const Bytes got = player.run(kSecond / 2);
            const int64_t fade = place ? kFade : 0; // a song's very first frame is never faded in
            checkBytes(slice(got, kFrame, fade, kSecond), slice(whole, kFrame, place + fade, kSecond / 2 - fade), kFrame, "from there");
            player.clean();
        }
}

TEST(a_pause_right_behind_a_seek_still_starts_there)
{
    // The new take is under way when the player comes to stand: it must not begin with the old place's last bit.
    const Sound sound = song(6);
    const Bytes whole = sound.stored();
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    player.send(Kind::Pause);
    player.settle();
    player.send(Kind::Seek, 150000);
    player.run(kSecond / 5);
    CHECK_SAME(player.state().where(player.state().clock.at(player.output.now())).frame, int64_t(150000));
    player.send(Kind::Play);
    const Bytes got = player.run(kSecond / 4);
    checkFade(slice(got, kFrame, kEdge, kFade - kEdge), whole, 150000 + kEdge, kFade - kEdge, 1.0 / 3.0, 1);
    checkBytes(slice(got, kFrame, kFade, kSecond), slice(whole, kFrame, 150000 + kFade, kSecond / 4 - kFade), kFrame, "from there");
    player.clean();
}

TEST(a_disk_that_is_too_slow_is_counted_and_nothing_is_skipped)
{
    const Sound sound = song(6);
    const Bytes whole = sound.stored(), file = makeWav(sound);
    Player player;
    player.gatedTrack(file, 1, 300000); // about a second and a half
    player.send(Kind::Play);
    Bytes got = player.run(3 * kSecond);
    State state = player.state();
    CHECK_SAME(state.stalls, uint64_t(1));
    const Segment stalled = state.segments.back();
    CHECK_SAME(stalled.rate, 0u);
    CHECK(stalled.frame > kSecond && stalled.frame <= 300000 / int64_t(kFrame));
    CHECK_SAME(stalled.sound, stalled.frame);
    checkBytes(slice(got, kFrame, 0, stalled.sound - kEdge), slice(whole, kFrame, 0, stalled.sound - kEdge), kFrame, "until then");
    checkFade(slice(got, kFrame, stalled.sound - kEdge, kEdge), whole, stalled.sound - kEdge, kEdge, 1 - 1.0 / kEdge, -1.0 / kEdge);
    checkSilence(slice(got, kFrame, stalled.sound, 3 * kSecond), "the wait");
    CHECK_SAME(state.where(3 * kSecond).frame, stalled.frame);

    player.gate->release(file.size());
    got = joined(got, player.run(2 * kSecond));
    state = player.state();
    const Segment on = state.segments.back();
    CHECK_SAME(on.rate, 48000u);
    CHECK_SAME(on.frame, stalled.frame);
    CHECK_SAME(int64_t(state.stalled), on.sound - stalled.sound);
    checkSilence(slice(got, kFrame, stalled.sound, on.sound - stalled.sound), "the wait");
    const int64_t rest = 5 * kSecond - on.sound - kEdge;
    checkBytes(slice(got, kFrame, on.sound + kEdge, rest), slice(whole, kFrame, on.frame + kEdge, rest), kFrame, "going on");
    CHECK_SAME(state.stalls, uint64_t(1));
    player.clean();
}

TEST(a_track_that_breaks_ends_with_its_reason_and_the_next_one_plays)
{
    const Sound first = song(1), second = song(1, 9);
    Bytes cut = makeWav(first);
    cut.resize(cut.size() / 2);
    Player player;
    player.track(cut, 1);
    player.send(Kind::Play);
    const Bytes got = player.run(kSecond);
    const int64_t there = (int64_t(cut.size()) - 44) / 4;
    checkBytes(slice(got, kFrame, 0, there - kEdge), slice(first.stored(), kFrame, 0, there - kEdge), kFrame, "what was there");
    checkFade(slice(got, kFrame, there - kEdge, kEdge), first.stored(), there - kEdge, kEdge, double(kEdge) / (kEdge + 1), 0);
    checkSilence(slice(got, kFrame, there, kSecond), "behind it");
    CHECK(player.state().results.back().kind == Result::Kind::TrackEnded);
    CHECK(player.state().results.back().reason.fault == Fault::CutShort);

    player.track(Bytes(5000, 'x'), 2);
    checkSilence(player.run(kSecond / 10), "a file that is none");
    CHECK(player.state().results.back().kind == Result::Kind::TrackFailed);
    CHECK_SAME(player.state().results.back().of, uint64_t(2));
    CHECK(player.state().results.back().reason.fault == Fault::NotThisFormat);
    CHECK(player.state().phase == State::Phase::Empty);

    player.track(makeWav(second), 3);
    player.settle();
    checkBytes(player.run(kSecond), second.stored(), kFrame, "the next track"); // nobody had said pause
    player.clean();
}

TEST(a_damaged_place_in_a_song_is_told_while_it_plays_and_the_song_goes_on)
{
    const Sound sound = song(3);
    std::vector<Mark> marks;
    const Bytes file = makeFlac(sound, marks), broken = destroyed(file, marks[20].at + 40, marks[21].at);
    const std::vector<Gap> wanted { { marks[20].frame, marks[21].frame - marks[20].frame, true } };
    Player player;
    player.track(broken, 1);
    player.send(Kind::Play);
    Bytes got = player.run(kSecond);
    CHECK(player.state().gaps == wanted); // it lies ahead: the player knows of it before it is heard
    got = joined(got, player.run(3 * kSecond));
    Reason reason;
    const auto track = openTrack(broken, reason);
    checkBytes(got, joined(readOn(*track), Bytes(size_t(kSecond) * kFrame)), kFrame, "the output");
    const State state = player.state();
    CHECK(state.gaps == wanted); // and still when it is over
    CHECK(state.results.back().kind == Result::Kind::TrackEnded && !state.results.back().reason.failed());
    CHECK_SAME(state.stalls, uint64_t(0));
    player.clean();
}

TEST(another_track_starts_with_its_first_frame_at_full_level)
{
    const Sound first = song(4), second = song(3, 9);
    Player player;
    player.track(makeWav(first), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    player.track(makeWav(second), 2);
    const Bytes got = player.run(kSecond);
    const int64_t begins = player.begins(2, 0).sound - kSecond, fade = begins - kFade;
    CHECK(fade >= 0);
    checkBytes(slice(got, kFrame, 0, fade), slice(first.stored(), kFrame, kSecond, fade), kFrame, "until then");
    checkFade(slice(got, kFrame, fade, kFade), first.stored(), kSecond + fade, kFade, 1, 0);
    checkBytes(slice(got, kFrame, begins, kSecond), slice(second.stored(), kFrame, 0, kSecond - begins), kFrame, "the new track");
    CHECK_SAME(player.output.opened(), 1u);
    player.clean();
}

TEST(a_track_chosen_while_nothing_is_heard_begins_untouched)
{
    const Sound first = song(1.25), second = song(3, 9);
    const Bytes file = makeWav(second);
    const char *const ways[] = { "play comes later", "play comes before the disk has it", "the song before was over" };
    for (int way = 0; way < 3; ++way) {
        const Case at(ways[way]);
        Player player;
        player.track(makeWav(first), 1);
        player.send(Kind::Play);
        player.run(way == 2 ? 3 * kSecond / 2 : kSecond);
        player.send(Kind::Pause);
        player.run(kSecond / 2);
        if (way == 2) {
            player.send(Kind::Play);
            player.run(kSecond / 10);
        }
        player.gatedTrack(file, 2, way == 1 ? 0 : file.size());
        if (way == 1)
            player.send(Kind::Play);
        if (way != 2)
            checkSilence(player.run(kSecond / 2), "before it");
        if (way == 1)
            player.gate->release(file.size());
        if (way == 0)
            player.send(Kind::Play);
        const Bytes got = player.run(kSecond);
        int64_t begins = 0;
        while (begins < kSecond && sampleAt(got, begins, 2, 0) == 0 && sampleAt(got, begins, 2, 1) == 0)
            ++begins;
        CHECK(begins <= kSecond * 60 / 1000);
        checkBytes(slice(got, kFrame, begins, kSecond), slice(second.stored(), kFrame, 0, kSecond - begins), kFrame, "the new track");
        player.clean();
    }
}

TEST(what_was_paused_does_not_start_again_while_another_place_is_on_its_way)
{
    const Sound sound = song(8);
    const Bytes whole = sound.stored(), file = makeWav(sound);
    constexpr int64_t place = 6 * kSecond;
    for (const bool under : { false, true }) {
        const Case at(under ? "the new take was under way when it came to stand" : "it stood already");
        Player player;
        player.gatedTrack(file, 1, UINT64_MAX);
        player.send(Kind::Play);
        player.run(kSecond);
        player.send(Kind::Pause);
        if (under)
            player.settle();
        else
            player.run(kSecond / 2);
        // The disk gives nothing of the new place, or enough for one take. The one that is made in its stead when the player
        // has come to stand has to come out of memory.
        player.gate->release(uint64_t(place + (under ? kSecond / 2 : 0)) * kFrame);
        player.send(Kind::Seek, place);
        if (under)
            player.run(kSecond / 2);
        player.send(Kind::Play);
        Bytes got = player.run(kSecond / 4);
        if (!under) {
            checkSilence(got, "before it");
            got.clear();
        }
        player.gate->release(UINT64_MAX);
        got = joined(std::move(got), player.run(kSecond));
        const int64_t frames = int64_t(got.size() / kFrame);
        int64_t begins = 0;
        while (begins <= kSecond * 60 / 1000 && (sampleAt(got, begins + kFade, 2, 0) != sampleAt(whole, place + kFade, 2, 0)
                                                 || sampleAt(got, begins + kFade, 2, 1) != sampleAt(whole, place + kFade, 2, 1)))
            ++begins;
        CHECK(begins <= kSecond * 60 / 1000);
        checkBytes(slice(got, kFrame, begins + kFade, frames), slice(whole, kFrame, place + kFade, frames - begins - kFade), kFrame,
                   "from there");
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
    }
}

TEST(a_track_of_another_format_gets_a_new_stream_and_is_exact)
{
    const Sound first = song(4), second = makeSound(96000, 6, 24, 96000);
    Player player;
    player.track(makeWav(first), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    player.track(makeWav(second), 2);
    int64_t faded = 0;
    for (; player.output.opened() < 2 && faded < kSecond; faded += kEdge)
        player.run(kEdge);
    CHECK(faded <= 4 * kEdge);
    CHECK(player.output.format() == second.format());
    checkBytes(player.run(second.frames()), second.stored(), second.format().frameBytes(), "the new track");
    CHECK_SAME(player.state().track, uint64_t(2));
    player.clean();
}

TEST(stop_fades_and_lets_everything_go)
{
    const Sound sound = song(4);
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    player.run(kSecond);
    player.send(Kind::Stop);
    const Bytes got = player.run(kSecond / 4);
    checkFade(got, sound.stored(), kSecond, kFade, 1, 0);
    CHECK(!player.output.running());
    CHECK(player.state().phase == State::Phase::Empty);
    CHECK(player.state().segments.empty());
    player.send(Kind::Play);
    player.settle();
    CHECK(player.state().results.back().kind == Result::Kind::Refused);
}

TEST(the_clock_tells_every_frame_and_level_from_one_record)
{
    const Sound sound = song(3);
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    Random random(3);
    int64_t played = 0;
    for (int i = 0; i < 60; ++i) {
        const int64_t step = 1 + random.below(1500);
        player.run(step);
        played += step;
        const Clock clock = player.state().clock;
        CHECK_SAME(clock.at(player.output.now()), played);
        CHECK_SAME(clock.at(player.output.now() + 10000000), played + kEdge);
        CHECK_SAME(clock.level(player.output.now()), 1.0);
    }
    player.send(Kind::Pause);
    player.run(kEdge);
    const Clock clock = player.state().clock;
    CHECK(std::abs(clock.level(player.output.now()) - 2.0 / 3.0) < 1e-9);
    CHECK_SAME(clock.at(player.output.now() + 1000000000), played + kFade); // it says already where it will stand
    CHECK_SAME(clock.level(player.output.now() + 1000000000), 0.0);
    player.run(kSecond / 10);
    CHECK_SAME(player.state().clock.level(player.output.now()), 0.0);
    CHECK_SAME(player.state().clock.at(player.output.now()), played + kFade);
}

TEST(late_and_repeated_commands_are_refused_and_every_answer_is_numbered)
{
    Player player;
    player.send(Kind::Seek, 5); // there is no track
    player.track(makeWav(song(1)), 1);
    player.number = 1;
    player.send(Kind::Play); // number 2 once more
    player.settle();
    const State state = player.state();
    CHECK_SAME(state.results.size(), size_t(3));
    CHECK(state.results[0].kind == Result::Kind::Refused);
    CHECK(state.results[1].kind == Result::Kind::Done);
    CHECK(state.results[2].kind == Result::Kind::Refused);
    CHECK(state.phase == State::Phase::Paused);
    for (size_t i = 0; i < 3; ++i)
        CHECK_SAME(state.results[i].serial, uint64_t(i + 1));
    CHECK_SAME(player.output.opened(), 0u); // a track that waits needs no output
}

TEST(a_pause_holds_for_the_next_track_when_there_is_none_now)
{
    Player player;
    player.track(Bytes(100), 1); // nobody can read it
    player.send(Kind::Play);
    player.run(4800);
    CHECK(player.state().phase == State::Phase::Empty);
    player.send(Kind::Pause);
    player.track(makeWav(song(1)), 2);
    player.run(4800);
    CHECK(player.state().phase == State::Phase::Paused);
    CHECK_SAME(player.output.opened(), 0u);
    player.send(Kind::Play);
    player.run(4800);
    CHECK(player.state().phase == State::Phase::Playing);
}

TEST(a_stream_counts_from_its_start_and_not_from_its_opening)
{
    // The test's clock runs on while an engine opens it. What passes until it starts is no part of the sound.
    MemoryOutput output;
    Planned given;
    output.advance(500);
    CHECK(!output.open(song(1).format(), given).failed());
    output.advance(7000);
    output.start();
    CHECK_SAME(output.heard(0).time, output.now());
}

TEST(two_engines_do_not_know_each_other)
{
    const Sound first = song(2), second = makeSound(44100, 1, 24, 88200);
    Player a, b;
    a.track(makeWav(first), 1);
    b.track(makeWav(second), 1);
    a.send(Kind::Play);
    b.send(Kind::Play);
    Bytes fromA, fromB;
    for (int i = 0; i < 20; ++i) {
        fromA = joined(fromA, a.run(first.frames() / 20));
        fromB = joined(fromB, b.run(second.frames() / 20));
    }
    checkBytes(fromA, first.stored(), kFrame, "the first");
    checkBytes(fromB, second.stored(), 4, "the second");
}

TEST(an_engine_can_be_closed_at_any_moment)
{
    const Bytes file = makeWav(song(3));
    for (int i = 0; i < 40; ++i) {
        Player player;
        if (i % 4 == 3)
            player.gatedTrack(file, 1, uint64_t(i) * 6000); // some are still being opened, some stall
        else
            player.track(file, 1);
        if (i % 2)
            player.send(Kind::Play);
        if (i % 3 == 0)
            player.send(Kind::Seek, 70000);
        if (i % 5 == 0)
            player.run(i * 100);
    }
}

TEST(hurried_seeks_end_at_the_last_place)
{
    // The clock runs on while the threads work, so takes come too late and are refused; the last seek still lands.
    const Sound sound = song(10);
    Player player;
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    player.run(kSecond / 4);
    Random random(17);
    int64_t place = 0;
    for (int i = 0; i < 200; ++i) {
        place = 1 + random.below(8 * kSecond);
        player.send(Kind::Seek, place);
        if (random.below(2))
            player.output.advance(uint32_t(random.below(3000)));
    }
    player.run(kSecond / 2);
    player.output.taken();
    const State state = player.state();
    const Segment last = state.segments.back();
    CHECK_SAME(last.frame, place);
    const int64_t from = player.state().where(state.clock.at(player.output.now())).frame;
    checkBytes(player.run(kSecond / 2), slice(sound.stored(), kFrame, from, kSecond / 2), kFrame, "after the last seek");
    CHECK_SAME(state.breaches, uint64_t(0));
}

TEST(a_jump_beyond_everything_ends_a_song_whose_length_nobody_knows)
{
    // Without a limit places run over the end of their numbers. At the device's own rate it is the memory-checked build that
    // stops at that; where the sound is converted they come out at the song's beginning.
    const Sound sound = song(2);
    std::vector<Mark> marks;
    Bytes file = makeFlac(sound, marks);
    file[21] &= 0xF0, std::fill_n(file.begin() + 22, 4, uint8_t(0)); // as a program leaves it that writes into a pipe
    file[marks[marks.size() - 2].at] ^= 0xFF;                        // and the last frame, which would tell, is broken
    Reason reason;
    const auto alone = openTrack(file, reason);
    CHECK(alone->frames() < 0);
    alone->seek(std::numeric_limits<int64_t>::max());
    CHECK_SAME(alone->position(), kFarthest);
    for (const int64_t place : { std::numeric_limits<int64_t>::max(), int64_t(1) << 62 })
        for (const Format &fixed : { Format {}, Format { 96000, 2, usualLayout(2), SampleType::F32, 32, false } }) {
            const Case at("to " + std::to_string(place) + (fixed.rate ? ", converted" : ""));
            Player player(fixed);
            player.track(file, 1);
            player.send(Kind::Play);
            player.run(kSecond / 2);
            player.send(Kind::Seek, place);
            const Bytes got = player.run(kSecond);
            checkSilence(slice(got, fixed.rate ? fixed.frameBytes() : kFrame, kSecond / 2, kSecond / 2), "behind the end");
            CHECK(player.state().results.back().kind == Result::Kind::TrackEnded);
            player.send(Kind::Seek, std::numeric_limits<int64_t>::min());
            const Bytes again = player.run(kSecond);
            if (!fixed.rate)
                checkBytes(slice(again, kFrame, kFade, kSecond / 2), slice(sound.stored(), kFrame, kFade, kSecond / 2), kFrame, "from its beginning");
            CHECK(player.state().phase == State::Phase::Playing);
        }
}

TEST(what_is_no_number_leaves_the_core_as_silence)
{
    // The render thread alone: nothing before it is known to make one.
    for (const auto &[type, bits] : { std::pair { SampleType::S16, 16u }, std::pair { SampleType::S32, 24u }, std::pair { SampleType::S32, 32u },
                                      std::pair { SampleType::F32, 32u }, std::pair { SampleType::F64, 64u } }) {
        const Case at(std::to_string(int(type)) + ", " + std::to_string(bits) + " bits");
        MemoryOutput output;
        Bell mixer, control;
        Render render(output, mixer, control);
        Take take(1, 24000, 0, nullptr, 1, true);
        for (int64_t i = 0; i < 24000; ++i) {
            *take.at(i) = i % 3 == 1 ? std::numeric_limits<double>::quiet_NaN() : 0.25;
            *take.depth(i) = 16;
        }
        take.released.store(24000);
        Planned given;
        CHECK(!output.open({ 48000, 1, 4, type, bits, false }, given).failed());
        render.offer(&take);
        render.want(Want::Play);
        render.start(given.format, 1);
        output.start();
        output.advance(960);
        const Bytes got = output.taken();
        CHECK_SAME(got.size(), size_t(960) * sampleBytes(type));
        for (size_t i = 0; i < 960; ++i)
            CHECK_SAME(valueAt(got, type, i), i % 3 == 1 ? 0.0 : 0.25);
        render.end();
    }
}

TEST(the_render_thread_takes_over_only_what_still_fits)
{
    // The render thread alone, with takes made by hand: 1 channel, each take one value.
    MemoryOutput output;
    Bell mixer, control;
    Render render(output, mixer, control);
    const Format format { 48000, 1, 4, SampleType::F64, 64, false };
    const auto take = [](int64_t begins, const Take *after, uint32_t number, double value) {
        auto made = std::make_unique<Take>(1, 24000, begins, after, number, true);
        for (int64_t i = begins; i < begins + 24000; ++i)
            *made->at(i) = value;
        made->released.store(begins + 24000);
        return made;
    };
    const auto values = [&output](uint32_t frames) {
        output.advance(frames);
        const Bytes bytes = output.taken();
        std::vector<double> out(bytes.size() / 8);
        std::memcpy(out.data(), bytes.data(), bytes.size());
        return out;
    };
    Planned given;
    CHECK(!output.open(format, given).failed());
    const auto first = take(0, nullptr, 1, 0.25);
    render.offer(first.get());
    render.want(Want::Play);
    render.start(given.format, 1);
    output.start();
    CHECK(values(1000) == std::vector<double>(1000, 0.25));

    const auto late = take(999, first.get(), 2, 0.5), stranger = take(3000, late.get(), 3, 0.5);
    for (const auto &wrong : { late.get(), stranger.get() }) {
        render.offer(wrong);
        CHECK(values(480) == std::vector<double>(480, 0.25));
        CHECK(wrong->fate.load() == Take::Fate::Refused);
    }
    const auto next = take(2100, first.get(), 4, 0.75);
    render.offer(next.get());
    const std::vector<double> got = values(480); // from frame 1960 on
    for (size_t i = 0; i < 480; ++i)
        CHECK_SAME(got[i], i < 140 ? 0.25 : 0.75);
    CHECK(first->fate.load() == Take::Fate::Over && next->fate.load() == Take::Fate::Playing);

    // Nothing more is released: silence, counted, and no frame is skipped.
    next->released.store(render.position());
    CHECK(values(480) == std::vector<double>(480, 0.0));
    CHECK_SAME(render.late(), uint64_t(480));
    CHECK_SAME(render.position(), int64_t(2440));

    // It broke off in the middle of a wave. It comes back with the very next frame, but out of silence.
    const auto rises = [](const std::vector<double> &sound) {
        for (size_t i = 0; i < sound.size(); ++i)
            if (!(std::abs(sound[i] - 0.75 * std::min(double(i) / 480.0, 1.0)) <= 1e-12))
                return false;
        return true;
    };
    next->released.store(2440 + 960);
    CHECK(rises(values(960)));
    CHECK(values(480) == std::vector<double>(480, 0.0)); // once more, now between two periods
    next->released.store(render.position() + 24000);
    CHECK(rises(values(960)));

    // While it was fading to a pause: then it has come to stand there.
    render.want(Want::Stand);
    CHECK(values(480).back() > 0.4);
    next->released.store(render.position());
    CHECK(values(480) == std::vector<double>(480, 0.0));
    next->released.store(render.position() + 24000);
    CHECK(values(960) == std::vector<double>(960, 0.0));
    CHECK(render.still());
    render.end();
}
