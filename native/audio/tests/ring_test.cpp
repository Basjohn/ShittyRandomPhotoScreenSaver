// What the Visualizers see: the sound that is heard at this very moment, whatever is done meanwhile, and the song as it is
// meant, whatever the speakers and the volume are. Read as another program reads it.
#include <array>
#include <chrono>
#include <deque>
#include <map>

#include "../src/engine/ring.h"
#include "numbers.h"
#include "player.h"
#include "ring_view.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000, kPeriod = 480;
constexpr double kRounded = 3e-7; // where 32 bit floats are faded over
const Format kStereo = stream(SampleType::F32);

// Never so loud that the limiter has anything to do.
Bytes soft(uint32_t rate, uint32_t channels, double seconds, uint64_t seed)
{
    Sound sound = makeLoud(rate, channels, 24, int64_t(seconds * rate), seed);
    for (int32_t &sample : sound.samples)
        sample /= 4;
    return makeWav(sound);
}

// A player that is looked at after every hundredth of a second. What lies in the ring for that moment has to be what the
// output was given, and what was seen ahead has to come unless the ring said meanwhile that it will not.
struct Watched {
    Player player { kStereo };
    std::unique_ptr<View> view;
    std::vector<float> given; // everything since the beginning, with the silence while the output was closed
    std::map<int64_t, std::array<float, 2>> plain; // what was given at full level, by its place in the sound
    struct Ahead {
        int64_t place;
        uint32_t revision;
        std::vector<float> sound;
    };
    std::deque<Ahead> ahead;
    Random random { 5 };
    double furthest = 0;
    int64_t compared = 0, loud = 0, came = 0, taken = 0, changed = 0, least = kNever;

    Watched()
    {
        player.ring(true);
        player.settle();
        view = std::make_unique<View>(player.state().ring);
        CHECK(view->there());
    }

    void run(int64_t frames)
    {
        for (; frames > 0; frames -= kPeriod)
            step();
    }

    void step()
    {
        const Bytes bytes = player.run(kPeriod);
        std::vector<float> now(size_t(kPeriod) * 2, 0.0f);
        std::copy_n(bytes.begin(), std::min(bytes.size(), now.size() * 4), reinterpret_cast<uint8_t *>(now.data())); // none, if the output is closed
        given.insert(given.end(), now.begin(), now.end());

        constexpr int64_t kLooked = 2048;
        const int64_t time = player.output.now();
        const View::Header header = view->header();
        const std::vector<float> seen = view->heard(time, kLooked);
        CHECK_SAME(seen.size(), size_t(kLooked) * 2);
        const int64_t place = header.place(time), first = place - kLooked, all = int64_t(given.size() / 2);
        if (header.stands(time)) {
            CHECK(std::all_of(seen.begin(), seen.end(), [](float value) { return value == 0.0f; }));
            CHECK(std::all_of(now.begin(), now.end(), [](float value) { return value == 0.0f; }));
            return;
        }
        for (int64_t i = std::max<int64_t>(kLooked - all, 0); i < kLooked; ++i)
            for (int64_t c = 0; c < 2; ++c) {
                const float is = seen[size_t(i * 2 + c)], was = given[size_t((all - kLooked + i) * 2 + c)];
                if (first + i < header.now.since) {
                    CHECK(is == 0.0f); // the sound before a pause is not a part of the present
                } else if (header.now.fadeFrom == 1.0 || first + i >= header.now.fadeBegins) {
                    furthest = larger(furthest, std::abs(double(is) - double(was)));
                    ++compared;
                    loud += was != 0.0f;
                }
            }
        CHECK(furthest <= kRounded);
        const bool playing = place < header.now.until;
        if (playing && header.now.until > header.lane.written) // more than anybody will ever want to know in advance
            least = std::min(least, header.lane.written - place);
        for (int64_t i = 0; i < kPeriod; ++i)
            if (const int64_t at = place - kPeriod + i; at >= header.now.since && header.level(at) == 1.0)
                plain[at] = { now[size_t(i * 2)], now[size_t(i * 2 + 1)] };
        for (; !ahead.empty() && ahead.front().place + 64 <= place; ahead.pop_front()) {
            const Ahead &then = ahead.front();
            bool same = true, whole = true;
            for (int64_t i = 0; i < 64; ++i)
                if (const auto found = plain.find(then.place + i); found == plain.end())
                    whole = false;
                else
                    for (size_t c = 0; c < 2; ++c)
                        same = same && std::abs(double(then.sound[size_t(i) * 2 + c]) - double(found->second[c])) <= kRounded;
            if (then.revision == header.now.revision && whole) {
                CHECK(same);
                ++came;
            }
            taken += then.revision != header.now.revision;
            changed += whole && !same;
        }
        plain.erase(plain.begin(), plain.lower_bound(place - kSecond));
        const int64_t from = place + random.below(20000);
        if (playing && from + 64 <= header.lane.written) {
            Ahead later { from, header.now.revision, std::vector<float>(128) };
            CHECK(view->copy(header, from, 64, later.sound.data()));
            if (ahead.empty() || ahead.back().place + 64 < from) // in their order
                ahead.push_back(std::move(later));
        }
    }
};

Equalizing drawn(std::vector<double> sliders, std::optional<double> pregain = {}) { return { std::move(sliders), {}, pregain }; }

// The file says itself how loud it is.
Bytes telling(Bytes wav, const std::string &note)
{
    const Bytes tag = id3Tag(4, { textFrame(note) });
    Writer behind;
    behind.text("id3 ").le(tag.size(), 4).bytes(tag).le(0, int(tag.size() % 2));
    wav.insert(wav.end(), behind.data.begin(), behind.data.end());
    const auto size = uint32_t(wav.size() - 8);
    std::memcpy(wav.data() + 4, &size, 4);
    return wav;
}

Sound softly(uint32_t rate, uint32_t channels, double seconds, uint64_t seed)
{
    Sound sound = makeLoud(rate, channels, 16, int64_t(seconds * rate), seed);
    for (int32_t &sample : sound.samples)
        sample /= 4;
    return sound;
}

Numbers numbersOf(const Sound &sound)
{
    Numbers all;
    for (const int32_t sample : sound.samples)
        all.push_back(double(sample) / 32768.0);
    return all;
}

double times(double dB) { return std::pow(10.0, dB / 20.0); }

// All that a player gives to the ear and to the Visualizers from the first frame of its first song on.
struct Shown {
    Player player { kStereo };
    std::unique_ptr<View> view;
    std::vector<float> heard, seen;

    explicit Shown(const Wishing &wishes = {}) { player.sound(wishes); }
    void run(int64_t frames)
    {
        if (!view) {
            player.ring(true);
            player.send(Kind::Play);
            player.settle();
            view = std::make_unique<View>(player.state().ring);
        }
        for (; frames > 0; frames -= kPeriod) {
            const Bytes now = player.run(kPeriod);
            const size_t had = heard.size();
            heard.resize(had + now.size() / 4);
            std::memcpy(heard.data() + had, now.data(), now.size());
            const size_t before = seen.size();
            seen.resize(heard.size());
            CHECK(view->copy(view->header(), int64_t(before / 2), int64_t((seen.size() - before) / 2), seen.data() + before));
        }
    }
};

// The frames [first, last) of the picture are this sound's from its frame `from` on, all at one level.
void checkSeen(const std::vector<float> &seen, const Numbers &sound, double level, int64_t first, int64_t last, int64_t from = 0, double most = 1e-6)
{
    CHECK(size_t(last) * 2 <= seen.size() && size_t(last - first + from) * 2 <= sound.size());
    for (int64_t i = first * 2; i < last * 2; ++i)
        if (!(std::abs(double(seen[size_t(i)]) - sound[size_t(i - first * 2 + from * 2)] * level) <= most))
            fail("the picture", 0, "frame " + std::to_string(i / 2) + " is " + std::to_string(seen[size_t(i)]) + " and not "
                     + std::to_string(sound[size_t(i - first * 2 + from * 2)] * level));
}

} // namespace

TEST(what_lies_in_the_ring_for_this_moment_is_what_is_heard)
{
    const Bytes songs[] = { soft(48000, 2, 5, 1), soft(44100, 2, 4, 2), soft(96000, 1, 3, 3) };
    int64_t came = 0, taken = 0, changed = 0, loud = 0, compared = 0, least = kNever;
    uint64_t refused = 0;
    double furthest = 0;
    for (uint64_t seed = 1; seed <= 4; ++seed) {
        const Case at("listener " + std::to_string(seed));
        Random random(seed);
        Watched watched;
        Player &player = watched.player;
        uint64_t id = 1;
        Wishing wishes;
        player.track(songs[0], id);
        player.send(Kind::Play);
        for (int i = 0; i < 60; ++i) {
            const Bytes &other = songs[random.below(3)];
            switch (random.below(9)) {
            case 0:
            case 1: player.send(Kind::Seek, random.below(3 * kSecond)); break;
            case 2:
                player.send(Kind::Pause);
                if (random.below(2)) { // the take from there is under way when the sound comes to stand: it is refused
                    player.settle();
                    player.send(Kind::Seek, random.below(3 * kSecond));
                    watched.run(10 * kPeriod);
                }
                break;
            case 3: player.track(other, ++id, random.below(2) * random.below(kSecond)); break;
            case 4:
                wishes.equalizer = drawn({});
                for (int64_t k = 10 * random.below(3); k > 0; --k)
                    wishes.equalizer.sliders.push_back(-double(random.below(12)));
                wishes.equalizer.sliders.resize(wishes.equalizer.sliders.size() / 10 * 10);
                if (wishes.equalizer.sliders.size() == 20)
                    wishes.equalizer.sliders.resize(15);
                player.sound(wishes);
                break;
            case 5:
                wishes.join = Join::Kind(random.below(3));
                wishes.seconds = 1.0;
                player.sound(wishes);
                break;
            case 6: player.next(other, ++id, player.state().track); break;
            default: break;
            }
            if (random.below(4))
                player.send(Kind::Play);
            watched.run((1 + random.below(90)) * kPeriod);
        }
        const State state = player.state();
        CHECK_SAME(state.limited, uint64_t(0));
        refused += state.refused;
        player.clean();
        came += watched.came, taken += watched.taken, changed += watched.changed, loud += watched.loud;
        compared += watched.compared, least = std::min(least, watched.least), furthest = std::max(furthest, watched.furthest);
    }
    note("of " + std::to_string(compared) + " numbers seen as they were heard the furthest was " + shown(decibels(furthest)) + " dB away; "
         + std::to_string(came) + " looks ahead came true, " + std::to_string(taken) + " were taken back, " + std::to_string(refused)
         + " takes were refused; at least " + shown(double(least) / 48.0, 0) + " ms lay ahead");
    CHECK(loud > compared / 2);
    CHECK(came > 1000 && taken > 0 && changed > 0 && refused > 0 && least > kSecond * 45 / 100);
}

TEST(what_is_seen_does_not_depend_on_the_speakers_the_volume_or_the_limiter)
{
    // Two players do the same, and only one of them has wishes for its speakers. A curve that raises the bass by 12 dB
    // makes the song too loud: the ring has it as it is.
    const Format format = stream(SampleType::F32, 8);
    const Bytes song = makeWav(makeLoud(44100, 2, 16, 8 * 44100));
    for (const Room::Upmix upmix : { Room::Upmix::Off, Room::Upmix::Surround }) {
        const Case at(upmix == Room::Upmix::Off ? "bass and distances" : "surround");
        Player plain(format), roomy(format);
        Wishing wishes;
        wishes.equalizer = drawn(std::vector<double>(10, 6.0), 0.0);
        std::vector<std::unique_ptr<View>> views;
        for (Player *player : { &plain, &roomy }) {
            if (player == &roomy) {
                wishes.room.upmix = upmix;
                wishes.room.crossover = 80.0;
                wishes.room.places[0].distance = 1.0;
                wishes.room.places[2].distance = 3.0;
                player->volume(0.2);
            }
            player->sound(wishes);
            player->ring(true);
            player->track(song, 1);
            player->send(Kind::Play);
            player->settle();
            views.push_back(std::make_unique<View>(player->state().ring));
        }
        float highest = 0;
        double furthest = 0;
        for (int i = 0; i < 60; ++i) {
            for (Player *player : { &plain, &roomy }) {
                if (i == 20)
                    player->send(Kind::Seek, 100000);
                if (i == 40 && player == &roomy)
                    player->mute(true);
                player->run(4800);
            }
            const View::Header one = views[0]->header(), two = views[1]->header();
            const int64_t place = one.place(plain.output.now()), until = std::min(one.lane.written, two.lane.written);
            CHECK_SAME(place, two.place(roomy.output.now()));
            CHECK(until - place > kSecond * 45 / 100);
            const int64_t count = until - std::max<int64_t>(place - 4800, 0);
            std::vector<float> first(size_t(count) * 8), second(first.size());
            CHECK(views[0]->copy(one, until - count, count, first.data()) && views[1]->copy(two, until - count, count, second.data()));
            // Behind the jump both begin anew, and a room lets the equalizer hear a little more of what was before.
            CHECK(i >= 20 || first == second);
            for (size_t k = 0; k < first.size(); ++k)
                furthest = larger(furthest, std::abs(double(first[k]) - double(second[k])));
            for (const float value : first)
                highest = larger(highest, std::abs(value));
        }
        CHECK(furthest <= kRounded);
        CHECK(highest > 1.2f && plain.state().limited > 0);
        CHECK(roomy.state().quieter > 0.0);
        roomy.clean();
    }
}

TEST(a_wish_for_the_speakers_is_not_seen)
{
    // It changes on the way, and what was mixed ahead is mixed again. Nothing of that shows.
    const Bytes song = soft(48000, 2, 6, 1);
    Player still(stream(SampleType::F32, 8)), moved(stream(SampleType::F32, 8));
    std::vector<std::unique_ptr<View>> views;
    for (Player *player : { &still, &moved }) {
        player->ring(true);
        player->track(song, 1);
        player->send(Kind::Play);
        player->settle();
        views.push_back(std::make_unique<View>(player->state().ring));
    }
    double furthest = 0;
    for (int i = 0; i < 80; ++i) {
        Wishing wishes;
        wishes.room.upmix = Room::Upmix(i / 7 % 3);
        wishes.room.crossover = i % 14 < 7 ? 0.0 : 100.0;
        moved.sound(wishes);
        for (Player *player : { &still, &moved })
            player->run(3 * kPeriod);
        const std::vector<float> one = views[0]->heard(still.output.now(), 2048), two = views[1]->heard(moved.output.now(), 2048);
        CHECK(!one.empty() && one.size() == two.size());
        for (size_t k = 0; k < one.size(); ++k)
            furthest = larger(furthest, std::abs(double(one[k]) - double(two[k])));
    }
    CHECK(views[1]->header().now.revision > 5);
    note("the ring with ever other wishes for the speakers is " + shown(decibels(furthest)) + " dB away from the one without any");
    CHECK(furthest <= kRounded);
}

TEST(every_block_says_which_song_it_is_from_where_in_it_and_what_begins)
{
    const Bytes first = telling(makeWav(makeLoud(44100, 2, 16, 3 * 44100)), "REPLAYGAIN_TRACK_GAIN=-7 dB");
    const Bytes second = soft(48000, 2, 6, 4);
    Player player { kStereo };
    Wishing wishes;
    wishes.leveling = Leveling::Track;
    player.sound(wishes);
    player.ring(true);
    player.track(first, 11);
    player.next(second, 12, 11);
    player.send(Kind::Play);
    player.settle();
    const View view(player.state().ring);
    std::vector<uint32_t> begun;
    int64_t next = 0; // block
    for (int i = 0; i < 60; ++i) {
        if (i == 15) { // for the ear alone
            wishes.more = -3.0;
            player.sound(wishes);
        }
        if (i == 45)
            player.send(Kind::Seek, 200000);
        player.run(4800);
        const State state = player.state();
        const View::Header header = view.header();
        const int64_t place = header.place(player.output.now());
        for (; (next + 1) * header.lane.frames <= place; ++next) {
            const int64_t begins = next * header.lane.frames;
            const ring::Block block = view.block(header, begins);
            CHECK(block.number == next && block.before == block.after);
            const Segment is = state.where(begins + block.from);
            CHECK_SAME(block.track, is.track);
            CHECK_SAME(block.rate, is.track == 11 ? 44100u : 48000u);
            CHECK(std::abs(block.frame - is.frame) <= 1);
            CHECK_SAME(block.heard, 3u);
            if (block.track == 11) {
                CHECK_SAME(block.loudness, -11.0f);
                CHECK_SAME(block.level, float(times(-7.0)));
            } else
                CHECK(block.level == 1.0f && std::isnan(block.loudness)); // nobody has said how loud it is
            if (block.begins) {
                begun.push_back(block.begins);
                const int64_t at = begins + block.from;
                CHECK(at == 0 || std::any_of(state.segments.begin(), state.segments.end(), [at](const Segment &one) { return one.sound == at; }));
            }
        }
    }
    CHECK((begun == std::vector<uint32_t> { ring::kNewTrack, ring::kNewTrack, ring::kJump }));
    player.clean();
}

TEST(every_song_is_seen_at_one_loudness_whatever_the_ear_gets)
{
    const Sound sound = softly(48000, 2, 1, 3);
    const Numbers all = numbersOf(sound);
    struct Way {
        const char *what;
        const char *tag;
        Loudness measured;
        Wishing wishes;
        double seen, heard; // dB
        double loudness;    // 0: nobody knows
    };
    Wishing leveled;
    leveled.leveling = Leveling::Track;
    for (const Way &way : { Way { "nobody knows it", nullptr, {}, {}, 0, 0, 0 },
                            Way { "nobody knows it, and it was to be levelled", nullptr, {}, { { Leveling::Track, -5.0 } }, 0, 0, 0 },
                            Way { "a tag", "REPLAYGAIN_TRACK_GAIN=-9 dB", {}, {}, -9, 0, -9 },
                            Way { "a tag, and all of it softer", "REPLAYGAIN_TRACK_GAIN=-9 dB", {}, { { Leveling::Track, -3.0 } }, -9, -12, -9 },
                            Way { "a tag for its album", "REPLAYGAIN_ALBUM_GAIN=-4 dB", {}, {}, -4, 0, -14 },
                            Way { "measured", nullptr, measuredAs(-8), {}, -10, 0, -8 },
                            Way { "measured and levelled", nullptr, measuredAs(-8), leveled, -10, -10, -8 },
                            Way { "soft, and there is no room for more", nullptr, measuredAs(-24, 0.95), leveled, 6, 0, -24 },
                            Way { "as soft as one may be to come up to the others", nullptr, measuredAs(-38), {}, 20, 0, -38 },
                            Way { "nearly silent, and it stays softer than they are", nullptr, measuredAs(-58), {}, 20, 0, -58 },
                            Way { "a tag and measured", "REPLAYGAIN_TRACK_GAIN=-3 dB", measuredAs(-13), leveled, -3, -3, -15 },
                            Way { "a tag nobody can mean, and measured", "REPLAYGAIN_TRACK_GAIN=40 dB", measuredAs(-8), leveled, -10, -10, -8 },
                            Way { "as loud as it should be", nullptr, measuredAs(-18), leveled, 0, 0, -18 } }) {
        const Case at(way.what);
        Shown shown(way.wishes);
        shown.player.volume(0.5);
        shown.player.track(way.tag ? telling(makeWav(sound), way.tag) : makeWav(sound), 1, 0, way.measured);
        shown.run(kSecond / 2);
        checkSeen(shown.seen, all, times(way.seen), 0, kSecond / 2, 0, way.seen == 0 ? 0.0 : 1e-6); // at that level bit for bit
        checkSeen(shown.heard, all, 0.5 * times(way.heard), 0, kSecond / 2);
        const View::Header header = shown.view->header();
        const ring::Block block = shown.view->block(header, header.place(shown.player.output.now()));
        CHECK(std::abs(block.level - times(way.seen)) < 1e-6);
        CHECK(way.loudness == 0 ? std::isnan(block.loudness) : std::abs(block.loudness - way.loudness) < 1e-5);
        shown.player.clean();
    }

    // The listener's own curve is seen, at that level.
    Wishing curved;
    curved.equalizer = drawn({ 6, 6, 3, 0, 0, 0, 0, 0, -6, -9 }, 0.0);
    Shown unknown(curved), known(curved);
    unknown.player.track(makeWav(sound), 1);
    known.player.track(makeWav(sound), 1, 0, measuredAs(-8));
    unknown.run(kSecond / 2);
    known.run(kSecond / 2);
    checkSeen(known.seen, { unknown.seen.begin(), unknown.seen.end() }, times(-10), 0, kSecond / 2);
    double most = 0;
    for (size_t i = 0; i < unknown.seen.size(); ++i)
        most = larger(most, std::abs(unknown.seen[i] - all[i]));
    CHECK(most > 0.02);
    CHECK(unknown.heard == known.heard);
}

TEST(a_number_that_comes_late_is_seen_from_there_on_and_never_heard)
{
    const Sound sound = softly(48000, 2, 5, 3);
    const Numbers all = numbersOf(sound);
    for (const Leveling leveling : { Leveling::Off, Leveling::Track }) {
        const Case at(leveling == Leveling::Off ? "not levelled" : "levelled");
        Shown plain({ leveling, 0.0 }), told({ leveling, 0.0 });
        for (Shown *one : { &plain, &told }) {
            one->player.track(makeWav(sound), 1);
            one->run(kSecond);
        }
        const uint32_t revision = told.view->header().now.revision;
        told.player.measured(1, measuredAs(-10, 0.3));
        for (Shown *one : { &plain, &told })
            one->run(kSecond);
        told.player.measured(1, measuredAs(-10, 0.3)); // once more is nothing new
        for (Shown *one : { &plain, &told })
            one->run(kSecond);

        // The ear gets the same numbers as if nobody had said anything, and nothing was mixed anew for it.
        CHECK(told.heard == plain.heard);
        CHECK(told.player.state().gain == plain.player.state().gain && told.player.state().pure);
        CHECK_SAME(told.view->header().now.revision, revision);
        size_t from = 0;
        while (told.seen[from] == plain.seen[from])
            ++from;
        const auto first = int64_t(from / 2) - 1;
        CHECK(first >= kSecond && first < kSecond + kSecond * 6 / 10);
        double level = 1.0;
        for (int64_t i = first; i < first + 1440; ++i)
            if (const double was = all[size_t(i) * 2]; std::abs(was) > 0.02) {
                const double is = told.seen[size_t(i) * 2] / was;
                CHECK(is <= level + 1e-4 && level - is < 0.05);
                level = is;
            }
        checkSeen(told.seen, all, times(-8), first + 1440, 3 * kSecond, first + 1440);
        const View::Header header = told.view->header();
        CHECK_SAME(told.view->block(header, header.place(told.player.output.now())).loudness, -10.0f);

        // Whoever plays it anew hears it, too.
        told.player.track(makeWav(sound), 2, 0, measuredAs(-10, 0.3));
        told.player.run(kSecond);
        const Gain gain = told.player.state().gain;
        CHECK(gain.source == (leveling == Leveling::Off ? Loudness::Source::None : Loudness::Source::Measured));
        CHECK(std::abs(gain.given - (leveling == Leveling::Off ? 0.0 : -8.0)) < 1e-9);
        told.player.clean();
    }

    // One that is as loud as it should be changes no number in the picture, and is told all the same.
    Shown shown;
    shown.player.track(makeWav(sound), 1);
    shown.run(kSecond / 2);
    shown.player.measured(1, measuredAs(-18, 0.3));
    shown.run(kSecond);
    checkSeen(shown.seen, all, 1.0, 0, kSecond * 3 / 2, 0, 0.0);
    const View::Header header = shown.view->header();
    CHECK_SAME(shown.view->block(header, header.place(shown.player.output.now())).loudness, -18.0f);
}

TEST(a_late_number_of_the_song_that_follows_mixes_nothing_again)
{
    // It comes before anything of that song was mixed, or when its beginning lies there already.
    const Sound first = softly(48000, 2, 2, 3), second = softly(48000, 2, 3, 4);
    for (const int64_t when : { kSecond, kSecond * 18 / 10 }) {
        const Case at("after " + std::to_string(when) + " frames");
        Shown shown;
        shown.player.track(makeWav(first), 1);
        shown.player.next(makeWav(second), 2, 1);
        shown.run(when);
        const uint32_t revision = shown.view->header().now.revision;
        shown.player.measured(2, measuredAs(-8, 0.3));
        shown.run(4 * kSecond - when);
        CHECK_SAME(shown.view->header().now.revision, revision);
        checkSeen(shown.heard, numbersOf(first), 1.0, 0, 2 * kSecond, 0, 0.0);
        checkSeen(shown.heard, numbersOf(second), 1.0, 2 * kSecond, 4 * kSecond, 0, 0.0);
        checkSeen(shown.seen, numbersOf(first), 1.0, 0, 2 * kSecond - 1440, 0, 0.0);
        const int64_t from = when == kSecond ? 0 : kSecond / 2; // so far the picture went over to it
        checkSeen(shown.seen, numbersOf(second), times(-10), 2 * kSecond + from, 4 * kSecond, from);
        shown.player.clean();
    }

    // Or shortly before it, when a filter that both go through may have read some of it. Numbers come all the time there,
    // and the first song ends at many a place between two of them.
    const Sound follows = softly(44100, 2, 1, 4);
    for (int64_t longer = 0; longer < 441; longer += 44) {
        const Case at(std::to_string(longer) + " frames longer");
        Sound turned = softly(44100, 2, 1, 3);
        turned.samples.resize(turned.samples.size() + size_t(longer) * 2, 0);
        Shown shown;
        shown.player.track(makeWav(turned), 1);
        shown.player.next(makeWav(follows), 2, 1);
        shown.run(kSecond * 4 / 10);
        const uint32_t revision = shown.view->header().now.revision;
        for (int i = 0; i < 20; ++i) {
            shown.player.measured(2, measuredAs(-8 - i % 2));
            shown.run(kSecond / 100);
        }
        CHECK_SAME(shown.view->header().now.revision, revision);
        shown.player.clean();
    }
}

TEST(a_song_in_six_channels_is_seen_at_its_loudness_with_every_channel_at_its_full_weight)
{
    const Sound left = softly(48000, 1, 1, 3);
    Sound sound { 48000, 6, 16, std::vector<int32_t>(left.samples.size() * 6) };
    Numbers wanted(left.samples.size() * 2, 0.0);
    for (size_t i = 0; i < left.samples.size(); ++i) {
        sound.samples[i * 6] = left.samples[i];
        wanted[i * 2] = double(left.samples[i]) / 32768.0;
    }
    for (const Leveling leveling : { Leveling::Off, Leveling::Track }) {
        Shown shown({ leveling, 0.0 });
        shown.player.track(makeWav(sound), 1, 0, measuredAs(-13));
        shown.run(kSecond / 2);
        checkSeen(shown.seen, wanted, times(-5), 0, kSecond / 2);
        const View::Header header = shown.view->header();
        CHECK(std::abs(shown.view->block(header, header.place(shown.player.output.now())).level - times(-5)) < 1e-6);
        shown.player.clean();
    }
}

TEST(from_song_to_song_the_picture_keeps_to_each_ones_own_level)
{
    // One is loud and one is soft. What is seen of them is the same whether the ear gets them levelled or as they are.
    for (const uint32_t rate : { 48000u, 44100u }) {
        const Case at(std::to_string(rate) + " Hz");
        const Sound first = softly(rate, 2, 2, 3), second = softly(rate, 2, 2, 4);
        Shown plain, leveled({ Leveling::Track, 0.0 });
        for (Shown *one : { &plain, &leveled }) {
            one->player.track(makeWav(first), 1, 0, measuredAs(-8, 0.2));
            one->player.next(makeWav(second), 2, 1, false, measuredAs(-22, 0.2));
            one->run(3 * kSecond);
            one->player.clean();
        }
        checkSeen(leveled.seen, { plain.seen.begin(), plain.seen.end() }, 1.0, 0, 3 * kSecond, 0, rate == 48000 ? 1e-6 : 2e-3);
        CHECK(plain.heard != leveled.heard);
        if (rate == 48000) { // for the ear they are untouched
            checkSeen(plain.heard, numbersOf(first), 1.0, 0, 2 * kSecond, 0, 0.0);
            checkSeen(plain.heard, numbersOf(second), 1.0, 2 * kSecond, 3 * kSecond, 0, 0.0);
            checkSeen(plain.seen, numbersOf(first), times(-10), 0, 2 * kSecond);
            checkSeen(plain.seen, numbersOf(second), times(4), 2 * kSecond + 240, 3 * kSecond, 240);
        }
    }

    // Noise, so that the two know nothing of each other. The second one is four times as strong. Each at its own level, and
    // both together while they lie over each other, they are as strong as one.
    const auto noise = [](double height, uint64_t seed) {
        Sound sound { 48000, 2, 16, {} };
        Random random(seed);
        for (int64_t i = 0; i < 4 * 48000 * 2; ++i)
            sound.samples.push_back(int32_t(32768.0 * height * (2.0 * random.unit() - 1.0)));
        return sound;
    };
    for (const auto &[one, two] : { std::pair { 0.1, 0.4 }, std::pair { 0.4, 0.1 } })
        for (const Leveling leveling : { Leveling::Off, Leveling::Track }) {
            const Case at(shown(one) + " and " + shown(two) + (leveling == Leveling::Off ? "" : ", levelled"));
            Shown over({ leveling, 0.0, Join::Kind::Crossfade, 2.0 });
            over.player.track(makeWav(noise(one, 5)), 1, 0, measuredAs(-18 + decibels(one / 0.2)));
            over.player.next(makeWav(noise(two, 6)), 2, 1, false, measuredAs(-18 + decibels(two / 0.2)));
            over.run(5 * kSecond);
            const double wanted = 0.2 * 0.2 / 3.0;
            for (size_t from = 0; from + 4800 <= over.seen.size(); from += 4800) {
                double power = 0;
                for (size_t i = from; i < from + 4800; ++i)
                    power += double(over.seen[i]) * over.seen[i] / 4800.0;
                const Case moment("at " + shown(double(from) / 96000.0, 2) + " s, " + shown(10.0 * std::log10(power / wanted), 2) + " dB off");
                CHECK(std::abs(10.0 * std::log10(power / wanted)) < 0.5);
            }
        }
}

TEST(no_song_gets_more_than_its_own_level_at_a_join_for_the_ear_or_the_picture)
{
    // Beside each player there are two that nobody tells anything: their songs were made as loud as they have to come out.
    const auto made = [](const Sound &sound, double level, double before, double behind) {
        Sound is { sound.rate, sound.channels, 24, {} };
        const double rise = sound.rate / 200, fall = double(sound.rate) * 3 / 100;
        for (int64_t i = 0; i < sound.frames(); ++i) {
            const double left = double(sound.frames() - i);
            double now = level;
            if (before < level && double(i) < rise)
                now = before + (level - before) * (0.5 - 0.5 * std::cos(3.14159265358979323846 * double(i) / rise));
            if (behind < level && left < fall)
                now = std::min(now, behind + (level - behind) * left / fall);
            for (uint32_t c = 0; c < sound.channels; ++c)
                is.samples.push_back(int32_t(std::lround(sound.samples[size_t(i) * sound.channels + c] * 256.0 * now)));
        }
        return makeWav(is);
    };
    const auto tune = [](uint32_t rate, uint64_t seed) { // as strong in the bass as it may be, up to the join and from it on
        Sound sound = makeLoud(rate, 2, 16, rate / 2, seed);
        for (int64_t i = 0; i < sound.frames(); ++i)
            for (size_t c = 0; c < 2; ++c) {
                int32_t &sample = sound.samples[size_t(i) * 2 + c];
                sample = sample / 64 + int32_t(1400.0 * std::cos(2.0 * 3.14159265358979323846 * 40.0 * double(i) / rate));
            }
        return sound;
    };
    double apart[2] = {}; // the furthest of ear and picture, where a filter for another rate lies between the two factors
    for (const auto &[one, two] : { std::pair { 48000u, 48000u }, std::pair { 44100u, 44100u }, std::pair { 44100u, 48000u }, std::pair { 48000u, 44100u } })
        for (const auto &[first, second] : { std::pair { -8.0, 12.0 }, std::pair { 12.0, -8.0 } })
            for (const Leveling leveling : { Leveling::Off, Leveling::Track })
                for (const bool bass : { false, true })
                    for (const int64_t when : { int64_t(0), kSecond / 2 - 2400, kSecond / 2 - 1920, kSecond / 2 - 1440, kSecond / 2 + 480 }) {
                        const Case at(std::to_string(one) + " and " + std::to_string(two) + " Hz, " + (first < second ? "up" : "down")
                                      + (leveling == Leveling::Off ? "" : ", levelled") + (bass ? ", with a curve" : "") + ", changed at "
                                      + std::to_string(when));
                        const Sound a = tune(one, 3), b = tune(two, 4);
                        const double ear[2] = { leveling == Leveling::Off ? 1.0 : times(first), leveling == Leveling::Off ? 1.0 : times(second) };
                        const double eye[2] = { times(first), times(second) };
                        Wishing plain, curved;
                        curved.equalizer = drawn({ 12, 9, 3, 0, 0, 0, 0, 0, 0, 0 });
                        const Wishing &before = bass ? curved : plain, &then = bass ? plain : curved;
                        Shown told(before), heard(before), seen(before);
                        Wishing same = before, later = then;
                        same.leveling = later.leveling = leveling;
                        told.player.sound(same);
                        told.player.track(makeWav(a), 1, 0, measuredAs(-18 - first, 0.1));
                        told.player.next(makeWav(b), 2, 1, false, measuredAs(-18 - second, 0.1));
                        heard.player.track(made(a, ear[0], ear[0], ear[1]), 1);
                        heard.player.next(made(b, ear[1], ear[0], ear[1]), 2, 1);
                        seen.player.track(made(a, eye[0], eye[0], eye[1]), 1);
                        seen.player.next(made(b, eye[1], eye[0], eye[1]), 2, 1);
                        if (when > 0) { // everything around the join is mixed once more, with a curve or without it
                            for (Shown *all : { &told, &heard, &seen })
                                all->run(when);
                            told.player.sound(later), heard.player.sound(then), seen.player.sound(then);
                        }
                        for (Shown *all : { &told, &heard, &seen })
                            all->run(kSecond - when);
                        const bool turned = one != 48000 || two != 48000;
                        for (size_t i = 0; i < told.heard.size(); ++i) {
                            const double off[2] = { std::abs(double(told.heard[i]) - heard.heard[i]), std::abs(double(told.seen[i]) - seen.seen[i]) };
                            if (!(off[0] <= 1e-6 && off[1] <= (turned ? 2e-3 : 1e-6)))
                                fail(!(off[0] <= 1e-6) ? "the ear" : "the picture", 0, "frame " + std::to_string(i / 2) + " is " + std::to_string(told.heard[i])
                                         + " and " + std::to_string(told.seen[i]) + ", not " + std::to_string(heard.heard[i]) + " and " + std::to_string(seen.seen[i]));
                            for (size_t which = 0; turned && which < 2; ++which)
                                apart[which] = std::max(apart[which], off[which]);
                        }
                        told.player.clean();
                    }
    note("at another rate the ear is at most " + shown(apart[0], 7) + " apart, the picture " + shown(apart[1], 7));
}

TEST(a_wait_for_the_disk_is_seen_as_a_gap)
{
    const Bytes file = makeWav(makeLoud(48000, 2, 16, 6 * kSecond));
    Player player { kStereo };
    player.ring(true);
    player.gatedTrack(file, 1, 300000);
    player.send(Kind::Play);
    const Numbers given = numbers(player.run(3 * kSecond), SampleType::F32);
    const View view(player.state().ring);
    const Segment waits = player.state().segments.back();
    CHECK_SAME(waits.rate, 0u);
    View::Header header = view.header();
    const ring::Block gap = view.block(header, waits.sound);
    CHECK(gap.begins == ring::kGap && gap.rate == 0 && gap.track == 1 && gap.frame == waits.frame);
    CHECK_SAME(gap.from, uint32_t(waits.sound % header.lane.frames));
    CHECK_SAME(view.block(header, waits.sound + 3 * header.lane.frames).heard, 0u);
    constexpr int64_t kBefore = 2000; // the sound fades out as it does for the ear
    std::vector<float> last(size_t(kBefore) * 2);
    CHECK(view.copy(header, waits.sound - kBefore, kBefore, last.data()));
    for (size_t i = 0; i < last.size(); ++i)
        CHECK(std::abs(double(last[i]) - given[size_t(waits.sound - kBefore) * 2 + i]) <= kRounded);
    std::vector<float> sound(size_t(kSecond) * 2, 1.0f);
    CHECK(view.copy(header, waits.sound, kSecond, sound.data()));
    CHECK(std::all_of(sound.begin(), sound.end(), [](float value) { return value == 0.0f; }));

    player.gate->release(file.size());
    player.run(kSecond);
    header = view.header();
    const Segment on = player.state().segments.back();
    const ring::Block again = view.block(header, on.sound);
    CHECK(again.begins == 0 && again.rate == 48000 && again.heard != 0); // the song goes on where it was
}

TEST(the_sound_is_there_only_while_somebody_wants_to_see_it)
{
    std::string last;
    std::unique_ptr<View> view;
    {
        Player player { kStereo };
        player.settle();
        CHECK(player.state().ring.empty());
        player.ring(true); // before there is any sound
        player.settle();
        const std::string name = player.state().ring;
        CHECK_SAME(name.size(), size_t(44));
        view = std::make_unique<View>(name);
        CHECK(view->there() && view->header().now.open == 1);
        const ring::Head head = view->head();
        CHECK(std::equal(std::begin(ring::kMagic), std::end(ring::kMagic), head.magic) && head.abi == SRPSS_AUDIO_RING_ABI && head.lanes == 1);
        player.track(soft(48000, 2, 6, 1), 1);
        player.send(Kind::Play);
        player.run(kSecond);
        CHECK_SAME(player.state().ring, name);
        CHECK(view->header().lane.written > kSecond);
        player.ring(true); // a second wish changes nothing
        player.run(kSecond / 10);
        CHECK_SAME(player.state().ring, name);

        player.ring(false);
        player.run(kSecond / 10);
        CHECK(player.state().ring.empty());
        const View::Header header = view->header();
        CHECK_SAME(header.now.open, 0u);
        CHECK(!View(name).there());
        player.run(kSecond);
        CHECK_SAME(view->header().lane.written, header.lane.written); // nobody writes there any more

        player.ring(true); // in the middle of a song
        player.settle();
        last = player.state().ring;
        CHECK(!last.empty() && last != name);
        view = std::make_unique<View>(last);
        player.run(kSecond / 10);
        const std::vector<float> seen = view->heard(player.output.now(), kSecond / 10);
        CHECK(!seen.empty() && std::any_of(seen.begin(), seen.end(), [](float value) { return value != 0.0f; }));
        player.clean();
    }
    CHECK_SAME(view->header().now.open, 0u); // the engine is gone
    CHECK(!View(last).there());
}

TEST(another_stream_counts_anew_and_gets_as_much_memory_as_it_needs)
{
    Player player; // the output takes every song as it is
    player.ring(true);
    player.settle();
    const std::string name = player.state().ring;
    const View view(name);
    CHECK_SAME(view.header().lane.rate, 0u); // there was no sound yet
    CHECK(view.heard(0, 100).empty());
    struct Stream {
        uint32_t rate, channels;
        double holds;
        bool same; // the memory
    };
    uint64_t id = 0;
    uint32_t epoch = view.header().now.epoch;
    for (const Stream &one : { Stream { 44100, 2, 23.7, true }, Stream { 192000, 8, 1.3, true }, Stream { 48000, 1, 43.6, true },
                               Stream { 384000, 8, 1.3, false } }) {
        const Case at(std::to_string(one.rate) + " Hz, " + std::to_string(one.channels) + " channels");
        const Sound sound = makeLoud(one.rate, one.channels, 24, one.rate * 3 / 4, id + 1);
        player.track(makeWav(sound), ++id);
        player.send(Kind::Play);
        player.run(4096); // the fade of the one before may lie in it
        player.run(one.rate / 4);
        const std::string now = player.state().ring;
        CHECK_SAME(now == name, one.same);
        const View seen(now);
        const View::Header header = seen.header();
        CHECK(header.lane.rate == one.rate && header.lane.channels == one.channels && header.lane.layout == usualLayout(one.channels));
        const double seconds = double(header.lane.frames) * header.lane.blocks / one.rate;
        CHECK(seconds >= one.holds);
        const Numbers given = numbers(player.run(one.rate / 100), player.output.format().type);
        const std::vector<float> got = seen.heard(player.output.now(), one.rate / 100);
        CHECK_SAME(got.size(), given.size());
        for (size_t i = 0; i < got.size(); ++i)
            if (got[i] != float(given[i]))
                fail("the ring", 0, "is not what was given at number " + std::to_string(i));
        if (one.same) {
            CHECK(header.now.epoch > epoch);
            epoch = header.now.epoch;
        } else {
            CHECK_SAME(view.header().now.open, 0u); // whoever still looks there is told
            CHECK(!View(name).there());
        }
    }
    player.clean();
}

TEST(a_player_that_stands_wakes_nobody_and_shows_silence)
{
    Watched watched;
    Player &player = watched.player;
    player.track(soft(48000, 2, 9, 1), 1);
    player.send(Kind::Play);
    watched.run(kSecond);
    player.send(Kind::Pause);
    watched.run(4 * kSecond);
    CHECK(!player.output.running());
    const uint64_t wakes = player.state().wakes;
    const uint64_t turn = watched.view->head().turn;
    player.output.advance(uint32_t(20 * kSecond));
    CHECK_SAME(player.state().wakes, wakes);
    CHECK_SAME(watched.view->head().turn, turn);
    player.send(Kind::Play);
    watched.run(kSecond);
    CHECK(watched.loud > kSecond);
}

TEST(a_reader_that_comes_too_late_is_told_and_never_gets_a_mixture)
{
    // The writer hurries as no player does, and the reader looks where it writes next.
    Reason reason;
    const std::shared_ptr<Ring> written = Ring::make(kStereo, reason);
    CHECK(written != nullptr);
    const View view(written->name());
    const std::vector<Segment> segments { { 0, 1, 0, 48000 } };
    const auto valueOf = [](int64_t frame, size_t c) { return float(frame % 4000037 * 2 + int64_t(c)); };
    std::atomic<bool> over { false };
    std::thread writer([&] {
        Random random(1);
        std::vector<float> sound;
        const int64_t all = effort() < 100 ? 24000000 : 2000000;
        for (int64_t place = 0; place < all;) {
            const int64_t count = 1 + random.below(1000);
            sound.clear();
            for (int64_t i = 0; i < count * 2; ++i)
                sound.push_back(valueOf(place + i / 2, size_t(i % 2)));
            written->write(place, sound.data(), count, segments);
            place += count;
            written->tell({}, place);
        }
        over.store(true);
    });
    Random random(2);
    int64_t good = 0, late = 0;
    std::string wrong;
    std::vector<float> got(600);
    while (!over.load() && wrong.empty()) {
        const View::Header header = view.header();
        const int64_t holds = int64_t(header.lane.blocks) * header.lane.frames;
        const int64_t first = std::max<int64_t>(header.lane.written - holds + random.below(3000), 0);
        if (header.lane.written < first + 300)
            continue;
        if (!view.copy(header, first, 300, got.data())) {
            ++late;
            continue;
        }
        ++good;
        for (size_t i = 0; i < got.size() && wrong.empty(); ++i)
            if (got[i] != valueOf(first + int64_t(i / 2), i % 2))
                wrong = "frame " + std::to_string(first + int64_t(i / 2)) + " is another one: number " + std::to_string(int64_t(got[i]))
                    + " in place of " + std::to_string(int64_t(valueOf(first + int64_t(i / 2), i % 2)));
    }
    writer.join();
    if (!wrong.empty())
        fail("the ring", 0, wrong);
    const View::Header header = view.header();
    const int64_t holds = int64_t(header.lane.blocks) * header.lane.frames, oldest = header.lane.written - holds;
    CHECK(good > 0 && late > 0);
    CHECK(!view.copy(header, oldest - header.lane.frames, 1, got.data())); // overwritten
    CHECK(view.copy(header, oldest + header.lane.frames, 300, got.data()));
    CHECK(!view.copy(header, header.lane.written + header.lane.frames, 1, got.data())); // not yet there
}

TEST(what_was_left_out_is_not_there_and_what_is_written_again_is_the_newer)
{
    Reason reason;
    const std::shared_ptr<Ring> ring_ = Ring::make(kStereo, reason);
    CHECK(ring_ != nullptr);
    const View view(ring_->name());
    const std::vector<Segment> segments { { 0, 1, 0, 48000 } };
    const std::vector<float> one(4096, 1.0f), two(4096, 2.0f);
    ring_->write(0, two.data(), 500, segments);
    ring_->begin(kStereo);
    ring_->write(100, one.data(), 2000, segments);
    std::vector<float> got(size_t(2100) * 2);
    View::Header header = view.header();
    ring_->tell({}, 0);
    header = view.header();
    CHECK_SAME(header.lane.written, int64_t(2100));
    CHECK(view.copy(header, 0, 2100, got.data()));
    CHECK(got[199] == 0.0f && got[200] == 1.0f);
    const uint32_t revision = header.now.revision;
    ring_->back(3000); // nothing is there yet
    CHECK_SAME(view.header().now.revision, revision);
    ring_->back(1300);
    header = view.header(); // known at once, before a number is changed
    CHECK(header.lane.written == 1300 && header.now.revision == revision + 1);
    ring_->write(1300, two.data(), 500, segments);
    ring_->tell({}, 0);
    CHECK(view.copy(view.header(), 0, 1800, got.data()));
    CHECK(got[2599] == 1.0f && got[2600] == 2.0f && got[3599] == 2.0f);

    ring_->write(10000, two.data(), 100, segments); // the frames between are left out
    CHECK(!view.copy(view.header(), 5000, 10, got.data()));
    ring_->begin(kStereo);
    CHECK(!view.copy(view.header(), 1300, 10, got.data())); // of the stream before
}

// The devices' clocks say when a frame is heard by the steady clock, and a reader in another program asks the system.
// tests/test_smp_ring.py says the same of Python's.
TEST(the_clock_of_the_ring_is_the_computers_own)
{
    for (int i = 0; i < 1000; ++i) {
        const int64_t before = View::clock();
        const int64_t is = std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
        const int64_t after = View::clock();
        CHECK(before <= is + 1000 && is <= after + 1000); // a microsecond for the rounding
    }
}

TEST(only_this_user_may_look_and_nobody_may_write)
{
    Reason reason;
    std::string name;
    {
        const auto memory = SharedMemory::make(4096, reason);
        CHECK(memory != nullptr && memory->bytes() == 4096);
        CHECK(std::all_of(memory->data(), memory->data() + 4096, [](std::byte is) { return is == std::byte(0); }));
        name = memory->name();
        CHECK(View(name).there());
        CHECK(SharedMemory::make(4096, reason)->name() != name);
#ifndef _WIN32
        struct stat info = {};
        const int file = shm_open(("/" + name).c_str(), O_RDONLY, 0);
        CHECK(file >= 0 && fstat(file, &info) == 0);
        ::close(file);
        CHECK_SAME(info.st_mode & 0777u, 0400u);
        if (geteuid() == 0) // may do everything everywhere
            note("run by the system's administrator, so nobody was asked whether it may write");
        else
#endif
            CHECK(!View::writable(name));
    }
    CHECK(!View(name).there());
    CHECK(!SharedMemory::make(size_t(1) << 60, reason) && reason.failed() && !reason.text.empty());
}

#ifndef _WIN32
TEST(what_a_killed_player_has_left_behind_is_cleared_away)
{
    const std::string dead = "srpss_audio_" + std::string(31, '0') + "1", alien = "srpss_other_1";
    for (const std::string &name : { dead, alien }) {
        const int file = shm_open(("/" + name).c_str(), O_CREAT | O_RDWR, 0400);
        CHECK(file >= 0 && ftruncate(file, 4096) == 0);
        ::close(file); // its lock is gone with it
    }
    Reason reason;
    const auto alive = SharedMemory::make(4096, reason), other = SharedMemory::make(4096, reason);
    CHECK(alive != nullptr && other != nullptr);
    CHECK(!View(dead).there());
    CHECK(View(alive->name()).there()); // it was there before the second one
    CHECK(View(alien).there());
    shm_unlink(("/" + alien).c_str());
}
#endif

TEST(the_ring_costs_next_to_nothing)
{
    const bool counts = effort() < 100;
    const double seconds = counts ? 5.0 : 0.05;
    std::string told;
    double heaviest = 0;
    for (const Format &format : { kStereo, Format { 192000, 8, 0x63F, SampleType::F32, 32, false } }) {
        Reason reason;
        const std::shared_ptr<Ring> written = Ring::make(format, reason);
        CHECK(written != nullptr);
        const int64_t period = format.rate / 100;
        const std::vector<Segment> segments { { 0, 1, 0, format.rate } };
        const std::vector<float> sound(size_t(period) * format.channels, 0.25f);
        int64_t place = 0;
        const double part = share(seconds, [&] {
            for (int64_t done = 0; done < int64_t(seconds * format.rate); done += period, place += period) {
                written->write(place, sound.data(), period, segments);
                written->tell({}, place);
            }
        });
        told += (told.empty() ? "" : ", ") + std::to_string(format.rate / 1000) + " kHz on " + std::to_string(format.channels) + " channels "
            + shown(part, 3) + " %";
        heaviest = std::max(heaviest, part);
    }
    note("the ring, of one core: " + told);
    CHECK(!counts || heaviest < 2.0);
}
