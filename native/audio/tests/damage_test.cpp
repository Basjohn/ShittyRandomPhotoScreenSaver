// The tests' own damage: that it reaches what it is meant to reach.
#include "../src/containers/container.h"
#include "flac_frames.h"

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
    const size_t at = 42 + 100 * 11; // here one begins
    CHECK_SAME(int(whole[at]), 0xFF);
    const auto headAt = [at](const Bytes &file, FlacFrame &frame) {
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
    CHECK_SAME(seedOf("20261224_123243_786103"), seedOf("20261224_123243_786103"));
    CHECK(seedOf("20261224_123243_786103") != seedOf("20261224_123243_786104"));
    CHECK(!wordOfRun().empty());
}
