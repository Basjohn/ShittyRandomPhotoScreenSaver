// The tests' own damage: that it reaches what it is meant to reach, that it ends, and that what a file may not do is told.
#include <thread>

#include "../src/base/md5.h"
#include "../src/containers/container.h"
#include "flac_frames.h"
#include "search/stopped.h"

using namespace srpss_audio;
using namespace test;

TEST(ape_the_sum_of_a_whole_file_says_whether_its_numbers_are_floats)
{
    const auto hex = [](const std::string &text) {
        Md5 sum;
        for (const char c : text) // one at a time gives what all together do
            sum.add(reinterpret_cast<const uint8_t *>(&c), 1);
        std::string all;
        for (const uint8_t byte : sum.finish())
            all += "0123456789abcdef"[byte >> 4], all += "0123456789abcdef"[byte & 15];
        return all;
    };
    CHECK_SAME(hex(""), "d41d8cd98f00b204e9800998ecf8427e"); // RFC 1321, A.5
    CHECK_SAME(hex("12345678901234567890123456789012345678901234567890123456789012345678901234567890"), "57edf4a22be3c955ac49da2e2107b67a");

    const Bytes sound(300000, 0x5A), tail(77, 3), table = Writer().le(80, 4).data;
    const auto file = [&](bool isFloat, bool isSaidToBe, bool hasSum) {
        const auto described = [&](bool floats) { return Writer().le(2000, 2).le(32 | (floats ? 4096 : 0), 2).le(73728, 4).le(6000, 4).le(1, 4).le(32, 2).le(2, 2).le(48000, 4).data; };
        Md5 sum;
        for (const Bytes &part : { sound, tail, described(isFloat), table })
            sum.add(part.data(), part.size());
        const Md5::Value value = sum.finish();
        Writer out;
        out.text("MAC ").le(3990, 2).le(0, 2).le(52, 4).le(24, 4).le(4, 4).le(0, 4).le(sound.size(), 8).le(tail.size(), 4);
        out.bytes(hasSum ? Bytes(value.begin(), value.end()) : Bytes(16, 0));
        return out.bytes(described(isSaidToBe)).bytes(table).bytes(sound).bytes(tail).data;
    };
    const auto found = [](const Bytes &bytes) {
        MemoryReader reader(bytes);
        Contents contents;
        const auto container = makeApeFile(reader, 0);
        CHECK(!container->open(contents, nullptr).failed()); // whoever plays it has to believe it
        return container->examine().fault;
    };
    for (const bool isFloat : { false, true }) {
        const Case at(isFloat ? "floats" : "whole numbers");
        CHECK_SAME(int(found(file(isFloat, isFloat, true))), int(Fault::None));
        CHECK_SAME(int(found(file(isFloat, !isFloat, true))), int(Fault::Unsupported));
        CHECK_SAME(int(found(file(isFloat, !isFloat, false))), int(Fault::None)); // no sum, no proof
        Bytes damaged = file(isFloat, isFloat, true);
        damaged[5000] ^= 1;
        CHECK_SAME(int(found(damaged)), int(Fault::None)); // it says that something is wrong, but not this
        damaged.resize(200000);
        CHECK_SAME(int(found(damaged)), int(Fault::None));
    }
}

TEST(mp3_a_wrong_checksum_is_damage_among_right_ones_only)
{
    // Frames of 128 kbit/s at 44.1 kHz as an encoder with checksums writes them, behind its notes; nobody unpacks them here.
    constexpr size_t kFrames = 60, kFrame = 417;
    using Which = std::function<bool(size_t)>;
    const auto made = [](const Which &isWrong) {
        Random random(4);
        Bytes file(kFrames * kFrame, 0);
        for (size_t i = 0; i < kFrames; ++i) {
            uint8_t *const p = file.data() + i * kFrame;
            p[0] = 0xFF, p[1] = 0xFA, p[2] = 0x90;
            for (size_t k = 8; k < 38; ++k)
                p[k] = uint8_t(random.next());
            uint32_t sum = 0xFFFF; // x^16 + x^15 + x^2 + 1, over the rest of the header and the side information
            for (const size_t k : { 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37 })
                for (int bit = 7; bit >= 0; --bit) {
                    const bool one = ((sum >> 15) ^ (uint32_t(p[k]) >> bit)) & 1;
                    sum = ((sum << 1) & 0xFFFF) ^ (one ? 0x8005u : 0u);
                }
            sum ^= isWrong(i) ? 0x0100 : 0;
            p[4] = uint8_t(sum >> 8), p[5] = uint8_t(sum);
        }
        Bytes notes = Writer().be(0xFFFB9000u, 4).be(0, 32).text("Info").be(3, 4).be(kFrames, 4).be((kFrames + 1) * kFrame, 4).data;
        notes.resize(kFrame); // so the frames are not counted, and found one by one
        notes.insert(notes.end(), file.begin(), file.end());
        return notes;
    };
    const auto check = [&](const char *what, const Which &isWrong, const Which &isDamaged) {
        const Case at(what);
        MemoryReader reader(made(isWrong));
        const auto open = [&reader] {
            Contents contents;
            auto container = makeFrameFile(reader, 0);
            CHECK(!container->open(contents, nullptr).failed());
            return container;
        };
        const auto straight = open();
        for (size_t i = 0; i < kFrames; ++i) {
            const Case frame("frame " + std::to_string(i));
            Packet packet;
            Reason reason;
            CHECK(straight->next(packet, reason) == Step::Packet);
            CHECK_SAME(packet.spoiled > 0, isDamaged(i));
            const auto jumped = open(); // and the same behind a jump
            CHECK(!jumped->seek(int64_t(i) * 1152).failed());
            do
                CHECK(jumped->next(packet, reason) == Step::Packet);
            while (packet.frame < int64_t(i) * 1152);
            CHECK_SAME(packet.spoiled > 0, isDamaged(i));
        }
    };
    const Which never = [](size_t) { return false; }, alone = [](size_t i) { return i == 20; };
    const Which three = [](size_t i) { return i >= 30 && i < 33; }, part = [](size_t i) { return i >= 20 && i < 40; };
    check("every one is right", never, never);
    check("one stands alone", alone, alone);
    check("so do the first and the last", [](size_t i) { return i == 0 || i == 20 || i == 59; }, alone); // a program that cut the song made them
    check("three in a row", three, three);
    check("a part whose loudness was changed", part, never);
    check("an encoder that wrote them all wrong", [](size_t) { return true; }, never);
    check("and hit a right one here and there", [](size_t i) { return i % 5 != 0; }, never);
    check("and hit more than half of them", [](size_t i) { return i % 7 < 3; }, never);
}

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
