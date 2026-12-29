// From one track to the next: joined to the sample, faded, laid over each other, changed at the last moment, late or broken.
#include <atomic>

#include "../src/io/reader.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000, kFade = 1440;
constexpr double kRounded = 2.5e-7; // two loud songs added up as 32 bit floats

// Loud all the time, and half as loud as it could be: two of them together stay below full scale, where nothing touches them.
Sound loud(double seconds, uint64_t seed = 1, uint32_t rate = 48000)
{
    Sound sound = makeLoud(rate, 2, 16, int64_t(seconds * rate), seed);
    for (int32_t &sample : sound.samples)
        sample /= 2;
    return sound;
}

// The frames [first, first + count) as a sound of their own.
Sound part(const Sound &sound, int64_t first, int64_t count)
{
    const auto at = sound.samples.begin() + ptrdiff_t(first * sound.channels);
    return { sound.rate, sound.channels, sound.bits, { at, at + ptrdiff_t(count * sound.channels) } };
}

// A sound as the mixer has it, at 48 kHz, with `front` groups of silent frames of its own before it and all that its filter
// has to say behind it.
Numbers mixed(const Sound &sound, int64_t front = 0, bool rings = false)
{
    Numbers all;
    for (const int32_t sample : sound.samples)
        all.push_back(std::ldexp(double(sample), 1 - int(sound.bits)));
    if (sound.rate == 48000)
        return all;
    const auto filter = std::make_shared<const RateFilter>(sound.rate, 48000);
    all.insert(all.begin(), size_t(front) * filter->down * sound.channels, 0.0);
    if (rings)
        all.resize(all.size() + size_t(filter->taps / 2) * sound.channels, 0.0);
    return resampled(filter, all, sound.channels);
}

// `got`, in stereo, is what is wanted from the frame `first` on.
void checkNear(const Numbers &got, const Numbers &wanted, double most, const char *what, int64_t first = 0, int64_t last = INT64_MAX)
{
    CHECK_SAME(got.size(), wanted.size());
    for (size_t i = size_t(first) * 2; i < got.size() && int64_t(i / 2) < last; ++i)
        if (!(std::abs(got[i] - wanted[i]) <= most))
            fail(what, 0, "frame " + std::to_string(i / 2) + " of " + std::to_string(got.size() / 2) + " is " + std::to_string(got[i])
                     + " instead of " + std::to_string(wanted[i]));
}

Numbers heard(Player &player, int64_t frames) { return numbers(player.run(frames), SampleType::F32); }

// Songs one behind the other. The first `over` frames of each lie over the last ones of the song before it.
Numbers crossfaded(const std::vector<Numbers> &songs, int64_t over)
{
    Numbers all;
    int64_t begins = 0;
    for (size_t k = 0; k < songs.size(); ++k) {
        const auto frames = int64_t(songs[k].size() / 2);
        all.resize(std::max(all.size(), size_t(begins + frames) * 2), 0.0);
        for (int64_t i = 0; i < frames; ++i) {
            const int64_t left = frames - i;
            double level = k > 0 && i < over ? std::sin(kTurn / 4.0 * double(i) / double(over)) : 1.0;
            if (k + 1 < songs.size() && left <= over)
                level *= std::cos(kTurn / 4.0 * double(over - left) / double(over));
            for (int64_t c = 0; c < 2; ++c)
                all[size_t((begins + i) * 2 + c)] += songs[k][size_t(i * 2 + c)] * level;
        }
        begins += frames - over;
    }
    return all;
}

// Both halves of a 44.1 kHz sound in one stream at another rate, and the same sound in one piece.
void proveCut(const std::vector<float> &sound, uint32_t channels, uint32_t rate, const std::vector<int64_t> &cuts)
{
    const uint32_t other = rate == 48000 ? 44100 : 48000;
    const auto frames = int64_t(sound.size() / channels);
    const auto play = [&](const std::vector<int64_t> &places) {
        Player player({ other, channels, usualLayout(channels), SampleType::F32, 32, false });
        uint64_t id = 0;
        for (size_t i = 0; i <= places.size(); ++i, ++id) {
            const int64_t from = i ? places[i - 1] : 0, to = i < places.size() ? places[i] : frames;
            const Bytes file = floatWav(rate, channels, { sound.begin() + ptrdiff_t(from * channels), sound.begin() + ptrdiff_t(to * channels) });
            if (i == 0)
                player.track(file, 1);
            else
                player.next(file, id + 1, id);
        }
        player.send(Kind::Play);
        const Bytes got = player.run(frames * other / rate + 4800);
        CHECK_SAME(ended(player.state()).size(), places.size() + 1);
        CHECK_SAME(player.output.opened(), 1u);
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
        return got;
    };
    checkBytes(play(cuts), play({}), channels * 4, "the song in pieces");
}

} // namespace

TEST(two_halves_of_a_song_follow_each_other_without_a_missing_or_an_extra_frame_in_every_format)
{
    std::string names;
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        const uint32_t rate = kind.name == "Opus" ? 48000 : 44100;
        const Sound whole = makeLoud(rate, 2, 16, rate * 2 + 777);
        const int64_t cut = 35001, rest = whole.frames() - cut;
        const Bytes first = kind.make(part(whole, 0, cut), {}), second = kind.make(part(whole, cut, rest), {});
        Player player;
        player.track(first, 1);
        player.next(second, 2, 1);
        player.settle();
        CHECK_SAME(player.state().next, uint64_t(2));
        player.send(Kind::Play);
        const Bytes got = player.run(whole.frames());
        checkBytes(got, kind.exact ? whole.stored() : joined(unpacked(first), unpacked(second)), player.output.format().frameBytes(),
                   "both halves");
        State state = player.state();
        CHECK(state.pure);
        CHECK_SAME(player.begins(2, 0).sound, cut);
        CHECK_SAME(state.track, uint64_t(2));
        CHECK_SAME(state.next, uint64_t(0));
        CHECK_SAME(state.frames, rest);
        const Bytes silence = player.run(rate / 10);
        CHECK(std::all_of(silence.begin(), silence.end(), [](uint8_t byte) { return byte == 0; }));
        state = player.state();
        CHECK(ended(state) == (std::vector<uint64_t> { 1, 2 }));
        CHECK(state.phase == State::Phase::Ended);
        CHECK_SAME(state.stalls, uint64_t(0));
        CHECK_SAME(player.output.opened(), 1u);
        player.clean();
        names += (names.empty() ? "" : ", ") + kind.name;
    }
    CHECK_SAME(fileKinds().size(), size_t(10));
    note("without a gap: " + names);
}

TEST(a_tone_cut_in_pieces_is_the_uncut_tone_at_another_rate)
{
    std::vector<float> sound;
    for (const double value : tone(997.0, 44100, 100000))
        sound.push_back(float(0.7 * value));
    for (const std::vector<int64_t> &cuts : std::vector<std::vector<int64_t>> {
             { 50000 }, { 44100 }, { 33333 }, { 1 }, { 99999 }, { 100, 101, 102, 5000, 60000, 60007 } }) {
        const Case at("cut at " + std::to_string(cuts[0]) + (cuts.size() > 1 ? " and more" : ""));
        proveCut(sound, 1, 44100, cuts);
    }
}

TEST(a_recorded_sound_cut_in_two_is_the_uncut_one_at_another_rate)
{
    Reason reason;
    auto reader = openFile(SRPSS_AUDIO_RECORDED, kNoStop, reason);
    const auto track = reader ? Track::open(std::move(reader), reason) : nullptr;
    if (!track)
        fail("open", 0, reason.text);
    CHECK(track->format().type == SampleType::F32);
    const Bytes stored = readOn(*track);
    std::vector<float> sound(stored.size() / 4);
    std::memcpy(sound.data(), stored.data(), stored.size());
    const auto frames = int64_t(sound.size() / track->format().channels);
    CHECK(frames > 15000);
    proveCut(sound, track->format().channels, track->format().rate, { frames / 2 + 1 });
    proveCut(sound, track->format().channels, track->format().rate, { frames / 3, frames / 2 });
}

TEST(songs_of_unlike_rates_follow_each_other_and_both_filters_ring_over_the_cut)
{
    for (const auto &[one, other] : { std::pair { 44100u, 48000u }, std::pair { 48000u, 96000u }, std::pair { 44100u, 96000u } }) {
        const Case rates(std::to_string(one) + " then " + std::to_string(other) + " Hz");
        const Sound first = loud(40001.0 / one + 1e-9, 1, one), second = loud(1, 9, other);
        const auto cut = int64_t(std::llround(40001.0 * 48000.0 / one));
        Numbers wanted = mixed(first, 0, true);
        const int64_t front = other == 48000 ? 0 : 200, down = other / 48000;
        const Numbers behind = mixed(second, front);
        const int64_t begins = cut - (other == 48000 ? 0 : front * down * 48000 / int64_t(other));
        wanted.resize(size_t(cut + kSecond) * 2, 0.0);
        for (size_t i = 0; i < behind.size() && size_t(begins) * 2 + i < wanted.size(); ++i)
            wanted[size_t(begins) * 2 + i] += behind[i];

        Player player(stream(SampleType::F32));
        player.track(makeWav(first), 1);
        player.next(makeWav(second), 2, 1);
        player.send(Kind::Play);
        const Numbers got = heard(player, cut + kSecond);
        CHECK_SAME(player.begins(2, 0).sound, cut);
        checkNear(got, wanted, kRounded, "both songs");
        // A song at the stream's own rate keeps its numbers as soon as the one before it is silent.
        CHECK_SAME(player.state().pure, other == 48000);
        player.clean();
    }
}

TEST(songs_laid_over_each_other_have_equal_power_and_never_lose_more_than_half)
{
    struct Row {
        double seconds, wish; // of each song and of the fade
        int64_t over;
        std::vector<uint32_t> rates;
    };
    for (const Row &row : { Row { 3, 1.25, 60000, { 48000, 48000 } }, Row { 1, 12, kSecond / 2, { 48000, 48000, 48000 } },
                            Row { 2, 0.5, kSecond / 2, { 44100, 48000, 96000 } } }) {
        const Case at(std::to_string(row.rates.size()) + " songs of " + shown(row.seconds) + " s, " + shown(row.wish, 2) + " s wished for");
        Player player(stream(SampleType::F32));
        player.sound({ Leveling::Off, 0.0, Join::Kind::Crossfade, row.wish });
        std::vector<Numbers> songs;
        for (size_t i = 0; i < row.rates.size(); ++i) {
            const Sound song = loud(row.seconds, 11 + i, row.rates[i]);
            songs.push_back(mixed(song));
            if (i == 0)
                player.track(makeWav(song), 1);
            else
                player.next(makeWav(song), i + 1, i);
        }
        player.send(Kind::Play);
        const Numbers wanted = crossfaded(songs, row.over);
        const auto length = int64_t(row.seconds * double(kSecond));
        Numbers got = heard(player, length);
        // From the middle on the second song is the one that is told of.
        CHECK_SAME(player.begins(2, row.over / 2 * row.rates[1] / 48000).sound, length - row.over + row.over / 2);
        CHECK_SAME(player.state().track, uint64_t(2));
        CHECK_SAME(player.state().where(length).frame, row.over * row.rates[1] / 48000);
        const Numbers more = heard(player, int64_t(wanted.size() / 2) - length);
        got.insert(got.end(), more.begin(), more.end());
        checkNear(got, wanted, kRounded, "the songs");
        player.run(kSecond / 10);
        CHECK_SAME(ended(player.state()).size(), row.rates.size());
        CHECK_SAME(player.output.opened(), 1u);
        CHECK_SAME(player.state().stalls, uint64_t(0));
        player.clean();
    }
}

TEST(a_song_fades_out_and_the_next_one_begins_as_it_was_made)
{
    for (const uint32_t rate : { 48000u, 44100u }) {
        const Case at(std::to_string(rate) + " Hz first");
        const Sound first = loud(3, 1, rate), second = loud(2, 9);
        constexpr int64_t over = kSecond;
        Numbers wanted = mixed(first);
        CHECK_SAME(int64_t(wanted.size()), 3 * kSecond * 2);
        for (size_t i = 0; i < size_t(over) * 2; ++i)
            wanted[wanted.size() - size_t(over) * 2 + i] *= std::cos(kTurn / 4.0 * double(i / 2) / double(over));
        const Numbers behind = mixed(second);
        wanted.insert(wanted.end(), behind.begin(), behind.end());
        Player player(stream(SampleType::F32));
        player.sound({ Leveling::Off, 0.0, Join::Kind::Fade, 1.0 });
        player.track(makeWav(first), 1);
        player.next(makeWav(second), 2, 1);
        player.send(Kind::Play);
        const Numbers got = heard(player, 5 * kSecond);
        checkNear(got, wanted, kRounded, "the songs");
        checkNear(got, wanted, 0.0, "the second song", 3 * kSecond);
        CHECK(player.state().pure);
        player.clean();
    }
}

TEST(songs_that_belong_together_are_never_faded)
{
    const Sound first = loud(2), second = loud(2, 9), third = loud(2, 5);
    Player player(stream(SampleType::F32));
    player.sound({ Leveling::Off, 0.0, Join::Kind::Crossfade, 0.5 });
    player.track(makeWav(first), 1);
    player.next(makeWav(second), 2, 1, true);
    player.next(makeWav(third), 3, 2);
    player.send(Kind::Play);
    Numbers both = mixed(first);
    const Numbers behind = mixed(second);
    both.insert(both.end(), behind.begin(), behind.end());
    checkNear(heard(player, 11 * kSecond / 2), crossfaded({ both, mixed(third) }, kSecond / 2), kRounded, "the songs");
    player.clean();
}

TEST(many_short_tracks_follow_each_other_exactly)
{
    const std::vector<int64_t> lengths { 1234, 5, 1, 40000, 700, 4096, 4097, 1, 1, 30000, 12, 20011 };
    for (const uint32_t rate : { 48000u, 44100u }) {
        const Case at(std::to_string(rate) + " Hz");
        int64_t frames = 0;
        for (const int64_t length : lengths)
            frames += length;
        const Sound whole = makeLoud(rate, 2, 16, frames);
        const auto play = [&](const std::vector<int64_t> &pieces) {
            Player player(rate == 48000 ? Format {} : stream(SampleType::F32));
            uint64_t id = 0;
            for (int64_t from = 0; const int64_t length : pieces) {
                const Bytes file = makeWav(part(whole, from, length));
                if (id == 0)
                    player.track(file, 1);
                else
                    player.next(file, id + 1, id);
                ++id, from += length;
            }
            player.send(Kind::Play);
            const Bytes got = player.run(frames * 48000 / rate + kSecond / 2);
            std::vector<uint64_t> order;
            for (uint64_t i = 1; i <= pieces.size(); ++i)
                order.push_back(i);
            CHECK(ended(player.state()) == order);
            CHECK_SAME(player.output.opened(), 1u);
            player.clean();
            return got;
        };
        checkBytes(play(lengths), play({ frames }), rate == 48000 ? 4 : 8, "all of them");
    }
}

TEST(naming_the_next_track_changes_no_number_of_this_one)
{
    const Sound first = loud(4), second = loud(1, 9), third = loud(1, 5);
    Player player;
    player.track(makeWav(first), 1);
    player.send(Kind::Play);
    Bytes got = player.run(kSecond);
    player.next(makeWav(second), 2, 1);
    got = joined(got, player.run(kSecond));
    CHECK(player.state().pure);
    player.next(makeWav(third), 3, 1);
    got = joined(got, player.run(3 * kSecond));
    checkBytes(got, joined(first.stored(), third.stored()), 4, "both songs");
    CHECK(ended(player.state()) == (std::vector<uint64_t> { 1, 3 }));
    CHECK(player.state().pure);
    player.clean();
}

TEST(the_next_track_can_be_chosen_until_the_last_moment_and_nothing_is_heard_of_it)
{
    // Half a second of the join is mixed already when another track is chosen, or none, or another way to join them.
    const Sound first = loud(2), second = loud(1, 9), third = loud(1, 5);
    const Numbers one = mixed(first), two = mixed(second), three = mixed(third);
    const auto after = [&one](const Numbers &more) {
        Numbers all = one;
        all.insert(all.end(), more.begin(), more.end());
        return all;
    };
    const char *const ways[] = { "another", "none", "one where there was none", "a fade", "no fade where there was one" };
    for (const int64_t left : { int64_t(70000), kSecond * 6 / 10, kSecond / 2, kSecond / 4, kSecond / 10 })
        for (int way = 0; way < 5; ++way) {
            const Case at(std::string(ways[way]) + ", " + std::to_string(left) + " frames before the end");
            Player player(stream(SampleType::F32));
            if (way == 4)
                player.sound({ Leveling::Off, 0.0, Join::Kind::Crossfade, 0.02 });
            player.track(makeWav(first), 1);
            if (way != 2)
                player.next(makeWav(second), 2, 1);
            player.send(Kind::Play);
            Numbers got = heard(player, 2 * kSecond - left);
            if (way == 1)
                player.next(nullptr, 0, 1);
            else if (way == 3)
                player.sound({ Leveling::Off, 0.0, Join::Kind::Crossfade, 0.02 });
            else if (way == 4)
                player.sound({});
            else
                player.next(makeWav(way == 0 ? third : second), way == 0 ? 3 : 2, 1);
            const Numbers more = heard(player, left + kSecond);
            got.insert(got.end(), more.begin(), more.end());
            Numbers wanted = way == 0 ? after(three) : way == 1 ? after(Numbers(two.size(), 0.0)) : after(two);
            if (way == 3) {
                wanted = crossfaded({ one, two }, 960);
                wanted.resize(got.size(), 0.0);
            }
            checkNear(got, wanted, kRounded, "the songs");
            CHECK_SAME(player.state().stalls, uint64_t(0));
            player.clean();
        }
}

TEST(a_song_is_mixed_again_out_of_memory_and_not_from_the_disk)
{
    const Sound first = loud(2), second = loud(1, 9);
    Player player(stream(SampleType::F32));
    player.gatedTrack(makeWav(first), 1, UINT64_MAX);
    player.send(Kind::Play);
    Numbers got = heard(player, 2 * kSecond - 12000);
    player.gate->release(0); // from here on that disk gives nothing
    player.next(makeWav(second), 2, 1);
    const Numbers more = heard(player, 12000 + kSecond), behind = mixed(second);
    got.insert(got.end(), more.begin(), more.end());
    Numbers wanted = mixed(first);
    wanted.insert(wanted.end(), behind.begin(), behind.end());
    checkNear(got, wanted, kRounded, "both songs");
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
}

TEST(a_pause_at_the_join_loses_no_frame)
{
    const Sound first = loud(2), second = loud(3, 9);
    const Bytes whole = joined(first.stored(), second.stored());
    for (const int64_t left : { int64_t(9600), int64_t(2000), int64_t(700), int64_t(-3000) })
        for (const bool released : { false, true }) {
            const Case at(std::to_string(left) + " frames before it" + (released ? ", the output let go" : ""));
            Player player;
            player.track(makeWav(first), 1);
            player.next(makeWav(second), 2, 1);
            player.send(Kind::Play);
            const int64_t place = 2 * kSecond - left;
            checkBytes(player.run(place), slice(whole, 4, 0, place), 4, "until the pause");
            player.send(Kind::Pause);
            player.run(released ? 4 * kSecond : kSecond / 2);
            CHECK_SAME(player.output.running(), !released);
            const State state = player.state();
            const int64_t stands = place + kFade, within = stands - 2 * kSecond;
            const Segment told = state.where(state.clock.at(player.output.now()));
            CHECK_SAME(told.track, uint64_t(within < 0 ? 1 : 2));
            CHECK_SAME(told.frame, within < 0 ? stands : within);
            player.send(Kind::Play);
            const Bytes got = player.run(kSecond);
            checkBytes(slice(got, 4, kFade, kSecond), slice(whole, 4, stands + kFade, kSecond - kFade), 4, "going on");
            player.clean();
        }
}

TEST(a_jump_back_from_the_join_plays_it_again)
{
    const Sound first = loud(3), second = loud(2, 9);
    const Bytes whole = joined(first.stored(), second.stored());
    Player player;
    player.track(makeWav(first), 1);
    player.next(makeWav(second), 2, 1);
    player.send(Kind::Play);
    player.run(3 * kSecond - 12000); // the join is mixed
    const int64_t place = 3 * kSecond - 30000;
    player.send(Kind::Seek, place);
    const Bytes got = player.run(kSecond * 3 / 2);
    const int64_t begins = player.begins(1, place).sound - (3 * kSecond - 12000);
    checkBytes(slice(got, 4, begins + kFade, kSecond), slice(whole, 4, place + kFade, kSecond), 4, "from there over the join");
    CHECK_SAME(player.state().track, uint64_t(2));

    // The first song is over: a jump that means it comes too late, one that means the second does not.
    player.engine.command({ ++player.number, Kind::Seek, 1, 5, nullptr, 1.0, false, {} });
    player.settle();
    CHECK(player.state().results.back().kind == Result::Kind::Refused);
    player.engine.command({ ++player.number, Kind::Seek, 2, 4800, nullptr, 1.0, false, {} });
    const Bytes again = player.run(kSecond / 2);
    const int64_t there = player.begins(2, 4800).sound - (3 * kSecond - 12000 + kSecond * 3 / 2);
    checkBytes(slice(again, 4, there + kFade, 9600), slice(second.stored(), 4, 4800 + kFade, 9600), 4, "in the second song");
    player.clean();
}

TEST(a_track_that_follows_can_be_jumped_to)
{
    const Sound first = loud(3), third = loud(1, 5), fourth = loud(1, 7);
    Player player;
    player.track(makeWav(first), 1);
    player.next(makeWav(loud(1, 9)), 2, 1);
    player.next(makeWav(third), 3, 2);
    player.next(makeWav(fourth), 4, 3);
    player.send(Kind::Play);
    player.run(kSecond);
    player.jump(9);
    player.settle();
    CHECK(player.state().results.back().kind == Result::Kind::Refused);
    player.jump(3);
    const Bytes got = player.run(5 * kSecond / 2);
    const int64_t begins = player.begins(3, 0).sound - kSecond;
    CHECK(begins >= 0 && begins <= kSecond * 60 / 1000 + kFade);
    checkBytes(slice(got, 4, begins, 2 * kSecond), joined(third.stored(), fourth.stored()), 4, "the tracks behind the jump");
    CHECK(ended(player.state()) == (std::vector<uint64_t> { 3, 4 }));
    player.clean();
}

TEST(a_track_that_must_have_another_stream_begins_behind_the_last_frame)
{
    const Sound first = loud(1), second = makeSound(96000, 6, 24, 96000);
    Player player;
    player.track(makeWav(first), 1);
    player.next(makeWav(second), 2, 1);
    player.send(Kind::Play);
    Bytes got = player.run(kSecond);
    checkBytes(got, first.stored(), 4, "the first song");
    int64_t waited = 0;
    for (; player.output.opened() < 2 && waited < kSecond; waited += 480) {
        got = player.run(480);
        CHECK(std::all_of(got.begin(), got.end(), [](uint8_t byte) { return byte == 0; }));
    }
    CHECK(waited <= 4 * 480);
    CHECK(player.output.format() == second.format());
    checkBytes(player.run(second.frames()), second.stored(), second.format().frameBytes(), "the second song");
    player.run(9600);
    CHECK(ended(player.state()) == (std::vector<uint64_t> { 1, 2 }));
    player.clean();
}

TEST(a_track_that_comes_late_begins_as_soon_as_it_is_there)
{
    const Sound first = loud(1), second = loud(2, 9);
    const Bytes file = makeWav(second);
    Player player;
    player.track(makeWav(first), 1);
    player.next(player.waiting(file), 2, 1);
    player.send(Kind::Play);
    Bytes got = player.run(3 * kSecond / 2);
    checkBytes(got, joined(first.stored(), Bytes(size_t(kSecond / 2) * 4)), 4, "the first song, whole, and silence");
    CHECK(player.state().phase == State::Phase::Opening);
    CHECK(ended(player.state()) == (std::vector<uint64_t> { 1 }));
    player.gate->release(UINT64_MAX);
    got = player.run(kSecond);
    int64_t begins = 0;
    while (begins < kSecond && std::all_of(got.begin() + begins * 4, got.begin() + begins * 4 + 4, [](uint8_t byte) { return byte == 0; }))
        ++begins;
    CHECK(begins <= kSecond * 60 / 1000);
    checkBytes(slice(got, 4, begins, kSecond), slice(second.stored(), 4, 0, kSecond - begins), 4, "the second song");
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
}

TEST(a_track_that_comes_late_is_laid_over_what_is_left)
{
    const Sound first = loud(3), second = loud(3, 9);
    const Numbers one = mixed(first), two = mixed(second);
    Player player(stream(SampleType::F32));
    player.sound({ Leveling::Off, 0.0, Join::Kind::Crossfade, 1.5 });
    player.track(makeWav(first), 1);
    player.next(player.waiting(makeWav(second)), 2, 1);
    player.send(Kind::Play);
    Numbers got = heard(player, 2 * kSecond); // it should have begun half a second ago
    player.gate->release(UINT64_MAX);
    const Numbers more = heard(player, 2 * kSecond);
    got.insert(got.end(), more.begin(), more.end());
    const Segment told = player.begins(2);
    const int64_t begins = told.sound - told.frame, over = 3 * kSecond - begins;
    CHECK(begins >= 2 * kSecond && begins <= 2 * kSecond + kSecond / 10);
    CHECK_SAME(told.frame, over / 2);
    Numbers wanted = crossfaded({ one, two }, over);
    wanted.resize(got.size());
    checkNear(got, wanted, kRounded, "before it comes in", 0, begins);
    checkNear(got, wanted, kRounded, "behind the change", begins + kFade);
    player.clean();
}

TEST(a_track_that_cannot_be_opened_is_told_and_left_out)
{
    const Sound first = loud(1), third = loud(1, 5);
    Bytes cut = makeWav(third);
    cut.resize(cut.size() / 2 / 4 * 4);
    Player player;
    player.track(makeWav(first), 1);
    player.next(Bytes(5000, 'x'), 2, 1);
    player.next(cut, 3, 2);
    player.next(makeWav(first), 4, 3);
    player.send(Kind::Play);
    const Bytes wanted = joined(joined(first.stored(), unpacked(cut)), first.stored());
    checkBytes(player.run(int64_t(wanted.size() / 4)), wanted, 4, "the songs that can be played");
    const State state = player.state();
    const auto told = [&state](Result::Kind kind, uint64_t of) {
        for (const Result &result : state.results)
            if (result.kind == kind && result.of == of)
                return result.reason.fault;
        fail("results", 0, "nothing is said of track " + std::to_string(of));
    };
    CHECK(told(Result::Kind::TrackFailed, 2) == Fault::NotThisFormat);
    CHECK(told(Result::Kind::TrackEnded, 3) == Fault::CutShort);
    CHECK_SAME(player.output.opened(), 1u);

    // Nothing but a broken one behind the last: the player comes to its end.
    player.track(makeWav(first), 5);
    player.next(Bytes(5000, 'x'), 6, 5);
    player.run(kSecond * 11 / 10);
    CHECK(player.state().phase == State::Phase::Ended);
    CHECK_SAME(ended(player.state()).back(), uint64_t(5));
    // And the first one chosen is broken: the one behind it is played.
    player.engine.command({ ++player.number, Kind::Track, 7, 0, player.waiting(Bytes(5000, 'x')), 1.0, false, {} });
    player.next(makeWav(third), 8, 7);
    player.settle();
    player.gate->release(UINT64_MAX);
    player.run(kSecond / 2);
    CHECK_SAME(player.state().track, uint64_t(8));
    player.clean();
}

TEST(what_follows_is_named_by_what_it_follows)
{
    Player player(stream(SampleType::F32));
    const Bytes file = makeWav(loud(1)), other = makeWav(loud(1, 9));
    const auto refused = [&player] {
        player.settle();
        return player.state().results.back().kind == Result::Kind::Refused;
    };
    player.next(file, 2, 1); // behind nothing
    CHECK(refused());
    player.track(file, 1);
    player.next(file, 2, 1);
    player.next(file, 3, 2);
    CHECK(!refused());
    player.next(file, 4, 9); // behind one nobody knows
    CHECK(refused());
    player.next(file, 2, 3); // a number that is in the row already
    CHECK(refused());
    player.next(file, 1, 2);
    CHECK(refused());
    player.next(file, 0, 2); // and one that is none
    CHECK(refused());
    player.next(other, 4, 1); // in place of both
    CHECK(!refused());
    CHECK_SAME(player.state().next, uint64_t(4));
    player.next(file, 5, 3); // that one is gone
    CHECK(refused());
    player.send(Kind::Play);
    const Numbers got = heard(player, 5 * kSecond / 2);
    Numbers wanted = mixed(loud(1));
    const Numbers behind = mixed(loud(1, 9));
    wanted.insert(wanted.end(), behind.begin(), behind.end());
    wanted.resize(got.size(), 0.0);
    checkNear(got, wanted, 0.0, "both songs");
    CHECK(ended(player.state()) == (std::vector<uint64_t> { 1, 4 }));
    player.next(file, 6, 1); // both are over
    CHECK(refused());
    player.next(file, 6, 4);
    CHECK(refused());

    for (const Wishes &wrong : { Wishes { Leveling::Off, 0.0, Join::Kind::Fade, 12.5 }, Wishes { Leveling::Off, 0.0, Join::Kind::Fade, -1.0 },
                                 Wishes { Leveling::Track, 25.0 }, Wishes { Leveling::Track, std::nan("") } }) {
        player.sound(wrong);
        CHECK(refused());
        CHECK(player.state().wishes == Wishes {});
    }
}

TEST(a_track_that_was_played_is_let_go_while_the_next_one_plays)
{
    // Its file can be moved, its memory is free, and its thread is gone.
    auto token = std::make_shared<int>(0);
    const std::weak_ptr<int> held = token;
    const Bytes file = makeWav(loud(1));
    Player player;
    player.engine.command({ ++player.number, Kind::Track, 1, 0,
                            [file, token](const std::atomic<bool> &, Reason &) { return std::make_unique<MemoryReader>(file); }, 1.0, false, {} });
    token.reset();
    player.next(makeWav(loud(40, 9)), 2, 1); // so long that nothing else happens
    player.send(Kind::Play);
    player.run(kSecond / 2);
    CHECK(!held.expired());
    player.run(3 * kSecond);
    CHECK(held.expired());
    player.clean();
}

TEST(the_next_file_is_opened_when_it_is_due_soon_and_not_before)
{
    auto opened = std::make_shared<std::atomic<bool>>(false);
    const Bytes file = makeWav(loud(0.1));
    Player player;
    player.track(makeWav(loud(33)), 1);
    player.next([file, opened](const std::atomic<bool> &, Reason &) {
        opened->store(true);
        return std::make_unique<MemoryReader>(file);
    }, 2, 1);
    player.send(Kind::Play);
    player.run(kSecond);
    CHECK(!opened->load()); // 32 seconds are left
    player.run(3 * kSecond);
    CHECK(opened->load());
    player.clean();
}

TEST(hurried_changes_end_as_the_last_one_said)
{
    // Tracks of three rates, every command at any moment while the clock runs on. The last ones hold.
    const std::vector<Bytes> files { makeWav(loud(0.4)), makeWav(loud(0.9, 3, 44100)), makeWav(loud(0.7, 4, 96000)),
                                     makeWav(loud(1.3, 5)), makeWav(loud(0.02, 6)) };
    const Sound last = loud(1, 21), behind = loud(1, 22);
    for (uint64_t seed = 1; seed <= uint64_t(std::max(6, effort() / 5)); ++seed) {
        const Case at("round " + std::to_string(seed));
        Random random(seed);
        Player player(stream(SampleType::F32));
        uint64_t id = 1, newest = 1;
        const auto any = [&]() -> const Bytes & { return files[size_t(random.below(int64_t(files.size())))]; };
        player.track(any(), 1);
        player.send(Kind::Play);
        for (int i = 0; i < 150; ++i) {
            const int64_t what = random.below(10);
            if (what < 4) {
                const uint64_t after = random.below(3) ? player.state().track : newest;
                player.next(any(), ++id, after, random.below(4) == 0);
                newest = id;
            } else if (what == 4) {
                player.sound({ Leveling::Off, 0.0, Join::Kind(random.below(3)), random.unit() });
            } else if (what == 5) {
                player.send(Kind::Seek, random.below(kSecond));
            } else if (what == 6) {
                player.jump(newest);
            } else if (what == 7) {
                player.send(random.below(2) ? Kind::Pause : Kind::Play);
            } else if (what == 8) {
                player.track(any(), ++id);
                newest = id;
            }
            if (random.below(3))
                player.output.advance(uint32_t(random.below(9000)));
        }
        player.sound({});
        player.track(makeWav(last), 1000);
        player.next(makeWav(behind), 1001, 1000);
        player.send(Kind::Play);
        player.settle();
        player.output.taken();
        const Numbers got = heard(player, 3 * kSecond / 2);
        Numbers wanted = mixed(last);
        const Numbers more = mixed(behind);
        wanted.insert(wanted.end(), more.begin(), more.end());
        size_t first = 0; // the sound before them fades out, or ends by itself and leaves a moment of silence
        while (first < size_t(kSecond / 2) && !std::equal(wanted.begin(), wanted.begin() + 16, got.begin() + ptrdiff_t(first * 2)))
            ++first;
        for (size_t i = first * 2; i < got.size(); ++i)
            if (const double due = wanted[i - first * 2]; got[i] != due) {
                const State state = player.state();
                fail("the last tracks", 0, "frame " + std::to_string(i / 2) + " is " + std::to_string(got[i]) + " instead of "
                         + std::to_string(due) + "; they begin at " + std::to_string(first) + ", " + std::to_string(state.stalls)
                         + " stalls, " + std::to_string(state.refused) + " takes refused, " + std::to_string(player.output.opened())
                         + " streams");
            }
        CHECK_SAME(player.state().breaches, uint64_t(0));
    }
}

namespace {

// What is heard now, by the output's clock.
Segment placeNow(Player &player)
{
    const State now = player.state();
    return now.where(now.clock.at(player.output.now()));
}

// What was heard just now goes on from this frame of a song, and is `wanted` from there on.
void checkLanding(Player &player, const Bytes &got, uint64_t track, int64_t place, const Numbers &wanted)
{
    const Numbers sound = numbers(got, SampleType::F32);
    const int64_t from = 2 * (player.begins(track, place).sound - placeNow(player).sound) + int64_t(sound.size());
    CHECK(from >= 0 && from < kSecond / 4);
    for (size_t i = size_t(from + 2 * kFade); i < sound.size(); ++i)
        CHECK(std::abs(sound[i] - wanted[i - size_t(from)]) <= kRounded);
}

} // namespace

TEST(a_song_that_changes_on_the_way_is_what_its_parts_are_when_they_are_joined)
{
    const auto make = [](uint32_t rate, uint32_t channels, uint32_t blocks, uint64_t seed) {
        Sound sound = makeLoud(rate, channels, 16, int64_t(blocks) * 4096, seed);
        for (int32_t &sample : sound.samples)
            sample /= 4;
        return sound;
    };
    const std::vector<std::vector<Sound>> rows {
        { make(32000, 2, 10, 1), make(24000, 2, 7, 2), make(48000, 2, 13, 3), make(44100, 1, 9, 4) },
        { make(44100, 1, 12, 1), make(44100, 6, 9, 2), make(44100, 2, 5, 3) },
        // Its end looks like its beginning: that it is odd shows only on the way.
        { make(48000, 2, 60, 1), make(44100, 2, 10, 2), make(48000, 2, 10, 3) },
    };
    const Bytes other = makeWav(make(48000, 2, 6, 9));
    for (size_t row = 0; row < rows.size(); ++row) {
        const Case name("row " + std::to_string(row));
        const std::vector<Sound> &parts = rows[row];
        const uint32_t rate = parts[0].rate;
        int64_t length = 0; // of the song, counted at the rate it begins with
        double seconds = 0;
        for (const Sound &one : parts) {
            length += (one.frames() * rate + one.rate / 2) / one.rate;
            seconds += double(one.frames()) / one.rate;
        }
        const auto play = [&](bool odd) {
            Player player({ kSecond, 2, usualLayout(2), SampleType::F32, 32, false });
            uint64_t last = 1;
            if (odd) {
                player.track(makeChangingFlac(parts), 1);
            } else {
                player.track(makeWav(parts[0]), 1);
                for (size_t i = 1; i < parts.size(); ++i, ++last)
                    player.next(makeWav(parts[i]), last + 1, last, true);
            }
            player.next(other, 100, last, true);
            player.send(Kind::Play);
            Bytes got;
            int64_t before = 0;
            for (double at = 0; at < seconds - 0.25; at += 0.25) {
                got = joined(std::move(got), player.run(kSecond / 4));
                if (!odd)
                    continue;
                const State state = player.state();
                CHECK(state.phase == State::Phase::Playing && state.track == 1 && state.next == 100);
                CHECK(state.format == parts[0].format());
                if (row < 2 || at > double(parts[0].frames()) / parts[0].rate - 3.0)
                    CHECK_SAME(state.frames, length);
                const int64_t place = placeNow(player).frame;
                CHECK(at == 0 || std::abs(place - before - rate / 4) <= int64_t(parts.size()) + 1); // evenly through all parts
                before = place;
            }
            got = joined(std::move(got), player.run(kSecond));
            const State state = player.state();
            CHECK_SAME(ended(state).size(), odd ? size_t(2) : parts.size() + 1);
            for (const Result &result : state.results)
                CHECK(!result.reason.failed());
            CHECK_SAME(player.output.opened(), 1u);
            CHECK_SAME(state.stalls, uint64_t(0));
            player.clean();
            return got;
        };
        checkBytes(play(true), play(false), 8, "the song in one file");
    }
}

TEST(a_jump_into_another_part_of_a_song_and_back)
{
    const Sound first = makeLoud(44100, 1, 16, 12 * 4096), second = makeLoud(48000, 2, 16, 20 * 4096, 2), third = makeLoud(44100, 2, 16, 40000, 3);
    const Bytes file = makeChangingFlac({ first, second, third });
    const int64_t behind = (second.frames() * 44100 + 24000) / 48000, length = first.frames() + behind + third.frames();
    Player player({ kSecond, 2, usualLayout(2), SampleType::F32, 32, false });
    player.track(file, 1);
    player.send(Kind::Play);
    player.run(kSecond / 10);
    CHECK_SAME(player.state().frames, length);
    // Into the second part, whose rate is the stream's: its numbers come through as they are. 147 frames there are 160 here.
    const int64_t steps = 200;
    player.send(Kind::Seek, first.frames() + steps * 147);
    player.settle();
    CHECK(player.state().phase == State::Phase::Playing && player.state().frames == length && player.state().format == first.format());
    const Bytes got = player.run(kSecond / 2);
    checkLanding(player, got, 1, first.frames() + steps * 147, mixed(part(second, steps * 160, second.frames() - steps * 160)));
    // To the third, back to the first, and to the very end.
    for (const int64_t place : { length - 30000, int64_t(1000), first.frames() - 1, first.frames(), length - 100 }) {
        const Case at("jump to " + std::to_string(place));
        player.send(Kind::Seek, place);
        player.settle();
        CHECK(player.state().phase == State::Phase::Playing && player.state().track == 1);
        player.run(kSecond / 20);
        const int64_t now = placeNow(player).frame;
        CHECK(now >= place - 1 && now <= std::min(place + 44100 / 20 + 2, length));
    }
    player.run(kSecond);
    CHECK(player.state().phase == State::Phase::Ended && ended(player.state()).size() == 1 && player.state().frames == length);
    CHECK_SAME(player.output.opened(), 1u);
    player.clean();
}

TEST(a_jump_into_a_part_that_nobody_has_seen_yet)
{
    // The file does not say that its sound changes on the way. The jump itself finds out, and by then it is under way.
    const Sound first = makeLoud(44100, 1, 16, 90 * 4096), second = makeLoud(48000, 2, 16, 40 * 4096, 2), third = makeLoud(44100, 2, 16, 40000, 3);
    const int64_t steps = 200, place = first.frames() + steps * 147;
    const Numbers wanted = mixed(part(second, steps * 160, second.frames() - steps * 160));
    for (const std::vector<Sound> &parts : { std::vector { first, second }, std::vector { first, second, first }, std::vector { first, second, third } })
        for (const bool heard : { false, true }) {
            const Case at(std::to_string(parts.size()) + " parts, " + (heard ? "while it is heard" : "at once"));
            Player player({ kSecond, 2, usualLayout(2), SampleType::F32, 32, false });
            player.track(makeChangingFlac(parts), 1, heard ? 0 : place);
            player.send(Kind::Play);
            if (heard) {
                player.run(kSecond / 10);
                player.send(Kind::Seek, place);
            }
            checkLanding(player, player.run(kSecond / 2), 1, place, wanted);
            CHECK(player.state().phase == State::Phase::Playing && ended(player.state()).empty());
            // And no further than there: what follows is joined to it as always.
            player.send(Kind::Seek, first.frames() + (second.frames() - 4800) * 147 / 160);
            player.run(kSecond / 2);
            CHECK_SAME(int(ended(player.state()).size()), parts.size() == 2 ? 1 : 0);
            player.clean();
        }
}

TEST(a_place_in_the_last_song_is_none_in_the_next_one)
{
    // The second song changes its rate long before the place to which somebody had jumped in the first one.
    const Sound first = loud(40, 1, 44100), one = makeLoud(44100, 2, 16, 45 * 4096, 2), two = makeLoud(48000, 2, 16, 40000, 3);
    Player player({ kSecond, 2, usualLayout(2), SampleType::F32, 32, false });
    player.track(makeWav(first), 1);
    player.next(makeChangingFlac({ one, two }), 2, 1);
    player.send(Kind::Play);
    player.send(Kind::Seek, first.frames() - 44100);
    player.run(2 * kSecond);
    const Segment now = placeNow(player);
    CHECK(now.track == 2 && now.frame > 40000 && now.frame < 48000);
    CHECK_SAME(player.begins(2).frame, int64_t(0));
    CHECK_SAME(ended(player.state()).size(), size_t(1));
    player.clean();
}

TEST(a_jump_behind_what_a_file_still_has_leads_to_the_next_song)
{
    // Half of a file is there, and it still says how long all of it was.
    for (const uint32_t rate : { 48000u, 44100u }) {
        const Sound first = loud(6, 1, rate), second = loud(2, 2, rate);
        std::vector<Mark> marks;
        Bytes file = makeFlac(first, marks);
        file.resize(marks[marks.size() / 2].at + 10);
        for (const bool follows : { true, false }) {
            const Case at(std::to_string(rate) + " Hz" + (follows ? "" : ", and nothing follows"));
            Player player({ kSecond, 2, usualLayout(2), SampleType::F32, 32, false });
            player.track(file, 1);
            if (follows)
                player.next(makeWav(second), 2, 1);
            player.send(Kind::Play);
            player.run(kSecond / 10);
            CHECK_SAME(player.state().frames, first.frames());
            player.send(Kind::Seek, first.frames() - rate / 2);
            const Bytes got = player.run(kSecond / 2);
            CHECK_SAME(ended(player.state()).size(), size_t(1));
            CHECK(player.state().results.back().reason.failed()); // it was not over there
            if (follows)
                checkLanding(player, got, 2, 0, mixed(second));
            else
                CHECK(player.state().phase == State::Phase::Ended);
            player.clean();
        }
    }
}

TEST(a_song_ends_with_a_reason_before_a_part_that_cannot_be_played)
{
    // The first part is longer than the half minute before whose end the next one is opened to be played.
    const Sound first = makeLoud(8000, 1, 16, 61 * 4096), second = makeLoud(48000, 2, 16, 10 * 4096, 2);
    const Bytes file = makeChangingFlac({ first, second });
    for (const int times : { 1, 2 }) { // the file is gone when it is to be opened once more
        const Case at("a file that can be opened " + std::to_string(times) + " times");
        auto opened = std::make_shared<std::atomic<int>>(0);
        const Opener some = [file, opened, times](const std::atomic<bool> &, Reason &reason) -> std::unique_ptr<Reader> {
            if ((*opened)++ < times)
                return std::make_unique<MemoryReader>(file);
            reason = cannotRead();
            return nullptr;
        };
        Player player({ kSecond, 2, usualLayout(2), SampleType::F32, 32, false });
        player.engine.command({ ++player.number, Kind::Track, 1, 0, some, 1.0, false, {} });
        player.next(makeWav(second), 2, 1, true);
        player.send(Kind::Play);
        player.run(kSecond / 10);
        // Every part is looked at early, so that the whole length is known.
        CHECK_SAME(player.state().frames, first.frames() + (times == 1 ? 0 : (second.frames() * 8000 + 24000) / 48000));
        player.run(2 * kSecond);
        CHECK_SAME(player.state().frames, first.frames());
        player.send(Kind::Seek, first.frames() - 8000);
        player.settle();
        player.run(kSecond * 3 / 2);
        const State state = player.state();
        CHECK(state.track == 2 && state.phase == State::Phase::Playing);
        CHECK(ended(state) == std::vector<uint64_t> { 1 });
        for (const Result &result : state.results) {
            CHECK(result.kind == Result::Kind::Done || result.kind == Result::Kind::TrackEnded);
            CHECK(result.reason.fault == (result.kind == Result::Kind::TrackEnded ? Fault::CannotRead : Fault::None));
        }
        player.clean();
    }
}
