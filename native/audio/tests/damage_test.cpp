// The tests' own damage: that it reaches what it is meant to reach, that it ends, and that what a file may not do is told.
#include <thread>

#include "../src/containers/container.h"
#include "flac_frames.h"
#include "search/stopped.h"

using namespace srpss_audio;
using namespace test;

TEST(damage_in_a_mended_flac_file_gets_through_to_the_decoder)
{
    constexpr uint32_t kPackets = 200;
    const Bytes whole = stillFlac(kPackets, uint64_t(kPackets) * 4096);
    Bytes same = whole;
    mendFlac(same);
    CHECK(same == whole); // nothing was wrong
    const auto handedOut = [](const Bytes &file) { // so many packets, and so often it is told that something is damaged
        MemoryReader reader(file);
        Contents contents;
        Reason reason;
        const auto container = openContainer(reader, 0, contents, reason);
        CHECK(container != nullptr);
        std::pair<uint32_t, uint32_t> found;
        for (;;) {
            Packet packet;
            const Step step = container->next(packet, reason);
            if (step == Step::End)
                return found;
            ++(step == Step::Packet ? found.first : found.second);
            if (step == Step::Failed && !container->skip(4096))
                return found;
        }
    };
    CHECK(handedOut(whole) == std::make_pair(kPackets, 0u));
    constexpr size_t at = 42 + 100 * 11; // here one begins
    CHECK_SAME(int(whole[at]), 0xFF);
    const auto headAt = [](const Bytes &file, FlacFrame &frame) {
        return readFlacFrame(file.data() + at, kFlacHeaderBytes, FlacInfo { 16, 65535, 44100, 1, 16, 0 }, frame);
    };

    Bytes broken = whole;
    broken[at + 7] ^= 0x11; // in the sound: the codec gets this packet and a doubt with it
    CHECK(handedOut(broken) == std::make_pair(kPackets, 1u));
    Bytes mended = broken;
    mendFlac(mended);
    CHECK(handedOut(mended) == std::make_pair(kPackets, 0u));
    CHECK_SAME(mended.size(), broken.size());
    CHECK_SAME(int(mended[at + 7]), 0x11); // the damage is still there

    broken = whole;
    broken[at + 4] ^= 0x11; // in the head: the packet's number
    FlacFrame frame;
    CHECK(!headAt(broken, frame));
    mendFlac(broken);
    CHECK(headAt(broken, frame));
    CHECK_SAME(frame.number, uint64_t(100 ^ 0x11));
}

TEST(each_run_has_damage_of_its_own_and_can_be_repeated)
{
    const Bytes file = makeWav(makeLoud(48000, 2, 16, 3000));
    const auto broken = [&file](const std::string &word, int round) {
        Random random = numbersOf(word, round, 5);
        return harmed(file, random);
    };
    for (int round = 0; round < 50; ++round) {
        const Case at("round " + std::to_string(round));
        const Bytes one = broken("20261224_123243_786103", round);
        CHECK(one == broken("20261224_123243_786103", round));
        CHECK(one != broken("20261224_123243_786104", round));
        CHECK(one != broken("20261224_123243_786103", round + 1));
    }
    CHECK(!wordOfRun().empty());
}

TEST(rounds_of_chance_end_when_their_time_is_over)
{
    const auto slow = [](Random &, int) { std::this_thread::sleep_for(std::chrono::milliseconds(20)); };
    const int done = rounds(0, 100, slow, 0.1);
    CHECK(done > 0 && done < 100);
}

TEST(a_damaged_file_that_costs_too_much_or_is_too_loud_is_told)
{
    const Sound sound = makeLoud(48000, 2, 16, 20000);
    const auto played = [&sound](const Limits &limits) {
        return endure(std::make_unique<MemoryReader>(makeWav(sound)), { 100, 15000, 0, 7000 }, 5000, limits);
    };
    const Trial good = played({});
    CHECK_SAME(good.wrong, std::string());
    CHECK_SAME(good.sound.size(), size_t(5 * 5000 * 4));
    CHECK(!played({ .seconds = 0 }).wrong.empty());
    if (effort() > 100)
        return; // the memory-checked build has its own memory functions
    CHECK(good.together > good.atOnce && good.atOnce > 0);
    CHECK(!played({ .atOnce = good.atOnce / 2 }).wrong.empty());
    CHECK(!played({ .together = good.atOnce }).wrong.empty());
}

TEST(a_jump_that_gives_another_sound_than_the_straight_way_is_told)
{
    // What is read once more is another number.
    struct Forgetful final : MemoryReader {
        using MemoryReader::MemoryReader;
        size_t read(uint64_t at, void *to, size_t n) override
        {
            const size_t got = MemoryReader::read(at, to, n);
            for (size_t i = 0; at >= 1000 && i < got && at + i < furthest; ++i)
                static_cast<uint8_t *>(to)[i] ^= 1;
            furthest = std::max(furthest, at + got);
            return got;
        }
        uint64_t furthest = 0;
    };
    const Bytes file = makeWav(makeLoud(48000, 2, 16, 20000));
    const std::array<int64_t, 4> places { 19000, 15000, 3000, 7000 };
    CHECK_SAME(endure(std::make_unique<MemoryReader>(file), places, 30000, { .alike = true }).wrong, std::string());
    CHECK_SAME(endure(std::make_unique<Forgetful>(file), places, 30000).wrong, std::string());
    const std::string wrong = endure(std::make_unique<Forgetful>(file), places, 30000, { .alike = true }).wrong;
    CHECK(wrong.find("behind a jump to frame 19000 ") == 0);
}

TEST(a_file_the_search_begins_with_is_measured_to_its_end)
{
    const Bytes file = makeWav(makeLoud(48000, 2, 16, 30000)), packed = Input::packed(file, { 1, 0xFF00, 3, 0x1234 }, 5);
    const Input input(packed.data(), packed.size());
    CHECK(input.file == file && input.reads == 5);
    CHECK(input.places == (std::array<int64_t, 4> { 1, std::numeric_limits<int64_t>::max(), 3, 0x1234 }));
    CHECK(input.patience >= 1000); // milliseconds: many times what a small file takes, under the checkers, too
}

TEST(a_song_that_goes_on_when_nobody_wants_it_any_more_is_told)
{
    // A disk on which each reading takes the processor 60 ms.
    struct Heavy final : MemoryReader {
        using MemoryReader::MemoryReader;
        size_t read(uint64_t at, void *to, size_t n) override
        {
            for (const std::clock_t began = std::clock(); std::clock() - began < 6 * CLOCKS_PER_SEC / 100;)
                ;
            return MemoryReader::read(at, to, n);
        }
    };
    const Bytes file = makeWav(makeLoud(48000, 2, 16, 30000));
    MemoryReader easy(file);
    for (const uint32_t reads : { 0u, 1u, 3u }) {
        Stop stop;
        CHECK_SAME(stopped(easy, reads, stop, 1.0), std::string());
        CHECK_SAME(stop.is.load(), reads > 0);
    }
    Heavy heavy(file);
    Stop stop;
    CHECK(stopped(heavy, 3, stop, 0.02).find("it went on for ") == 0);
}
