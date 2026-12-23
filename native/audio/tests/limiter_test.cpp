// Nothing passes full scale, and what stays within it is not touched: the limiter alone, behind a reel, and in the player.
#include "../src/engine/finish.h"
#include "../src/sound/limiter.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000;

struct Limited {
    Numbers sound;
    std::vector<uint8_t> changed; // frame by frame
};

// All of a sound through a new limiter, in pieces of changing size, and every frame back in its place.
Limited limited(Numbers sound, uint32_t channels, uint32_t rate, uint64_t seed = 1)
{
    Limiter limiter(rate, channels);
    Random random(seed);
    sound.resize(sound.size() + size_t(limiter.ahead()) * channels, 0.0);
    const auto frames = int64_t(sound.size() / channels);
    Limited out { {}, std::vector<uint8_t>(size_t(frames)) };
    for (int64_t done = 0; done < frames;) {
        const int64_t count = std::min(1 + random.below(Limiter::kMostFed), frames - done);
        limiter.pass(sound.data() + size_t(done) * channels, count, out.changed.data() + done, nullptr);
        done += count;
    }
    out.sound.assign(sound.begin() + ptrdiff_t(limiter.ahead() * channels), sound.end());
    out.changed.erase(out.changed.begin(), out.changed.begin() + ptrdiff_t(limiter.ahead()));
    return out;
}

double highestOf(const Numbers &sound)
{
    double most = 0;
    for (const double value : sound)
        most = std::max(most, std::abs(value));
    return most;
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

} // namespace

TEST(nothing_passes_full_scale_and_only_what_is_near_it_is_changed)
{
    for (const uint32_t rate : { 8000u, 44100u, 192000u })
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

TEST(a_sound_that_ends_at_full_scale_goes_through_bit_for_bit)
{
    Reason reason;
    auto reader = openFile(SRPSS_AUDIO_RECORDED, reason);
    const auto track = reader ? Track::open(std::move(reader), reason) : nullptr;
    if (!track)
        fail("open", 0, reason.text);
    Numbers music = numbers(readOn(*track), track->format().type);
    const double most = highestOf(music);
    for (double &value : music)
        value /= most;
    CHECK_SAME(highestOf(music), 1.0);
    const Limited played = limited(music, track->format().channels, track->format().rate);
    CHECK(played.sound == music);
    CHECK(std::none_of(played.changed.begin(), played.changed.end(), [](uint8_t is) { return is != 0; }));
}

TEST(soon_after_a_single_peak_the_sound_is_its_own_again)
{
    // One sample too high, then three seconds that touch both ends of the scale.
    Random random(8);
    Numbers noise { 1.5, 1.5 };
    for (int64_t i = 0; i < 3 * kSecond; ++i) {
        const double value = 2.0 * random.unit() - 1.0;
        noise.push_back(i % 100 == 0 ? 1.0 : value);
        noise.push_back(i % 100 == 50 ? -1.0 : value);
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
        steepest = std::max(steepest, std::abs(level[i] - level[i - 1]));
    CHECK(steepest < (1.0 - 1.0 / 1.8) * 2.1 / double(ahead)); // over all of the time it has, and gently at both ends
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
        worst = std::max(worst, added);
        CHECK(added < cut - 15.0);
    }
    note("what the limiter adds to a tone 3 dB above full scale: " + told);
    CHECK(worst < -30.0);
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
        const auto open = [song](Reason &) { return std::make_unique<MemoryReader>(song); };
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
    CHECK(highestOf(whole) <= 1.0 && highestOf(whole) > 0.99);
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
    Player player(stream(SampleType::F32));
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
        CHECK(level > 0.68 && level < 1.0 + 1e-5); // 3 dB of the one limiter, and nothing else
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
            const double most = highestOf(numbers(player.run(2 * kSecond), type));
            CHECK(most > 0.97);
            CHECK(most <= (type == SampleType::S16 ? 32766.0 / 32768.0 : 1.0)); // below the last step nothing can have been cut
            CHECK(player.state().limited > uint64_t(kSecond / 2));
            player.clean();
        }
}
