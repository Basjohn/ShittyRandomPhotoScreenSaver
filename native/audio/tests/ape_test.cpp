// Monkey's Audio, from its own SDK and from the tests' own encoder (ape.h).
#include "ape.h"

#include <bit>
#include <chrono>
#include <cstdio>
#include <map>

#include "../src/base/bytes.h"
#include "../src/measure.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kShort = 73728; // frames in a packet of today's version, up to its third level

void prove(const Sound &sound, const Bytes &file, uint32_t speakers = 0)
{
    Format format = sound.format();
    format.layout = speakers ? speakers : format.layout;
    proveExact(file, format, sound.stored());
}

const AddFileKind apeFiles({ "Monkey's Audio", [](const Sound &sound, const std::vector<std::string> &notes) {
    return Writer().bytes(sdkPack(sourceOf(sound), 2000)).bytes(apeTag(notes)).data;
} });

std::string nameOf(uint32_t level, uint32_t bits, uint32_t channels)
{
    return std::to_string(level) + ", " + std::to_string(bits) + " bit, " + std::to_string(channels) + " channels";
}

// A sound in short packets, so that a few seconds have many.
Bytes inPackets(const Sound &sound, int64_t perPacket, uint32_t level = 2000)
{
    const ApeShape shape { .level = level, .perPacket = perPacket };
    return makeApe(sourceOf(sound), shape, sdkPackets(sourceOf(sound), shape));
}

Bytes changed(Bytes file, size_t at, uint64_t value, int n)
{
    const Bytes bytes = Writer().le(value, n).data;
    std::copy(bytes.begin(), bytes.end(), file.begin() + ptrdiff_t(at));
    return file;
}

// A file with holes full of zeros, which counts what is read of it.
class HollowReader final : public Reader {
public:
    HollowReader(std::map<uint64_t, Bytes> pieces, uint64_t bytes, size_t *count = nullptr)
        : pieces_(std::move(pieces)), bytes_(bytes), count_(count)
    {
    }
    uint64_t size() const override { return bytes_; }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (at >= bytes_)
            return 0;
        n = size_t(std::min<uint64_t>(n, bytes_ - at));
        std::memset(to, 0, n);
        for (const auto &[begin, piece] : pieces_) {
            const uint64_t from = std::max(at, begin), end = std::min(at + n, begin + piece.size());
            if (from < end)
                std::memcpy(static_cast<uint8_t *>(to) + (from - at), piece.data() + (from - begin), size_t(end - from));
        }
        if (count_)
            *count_ += n;
        return n;
    }

private:
    std::map<uint64_t, Bytes> pieces_;
    uint64_t bytes_;
    size_t *count_;
};

std::unique_ptr<Track> openCounted(const Bytes &file, size_t &count)
{
    Reason reason;
    auto track = Track::open(std::make_unique<HollowReader>(std::map<uint64_t, Bytes> { { uint64_t(0), file } }, file.size(), &count), reason);
    CHECK(track != nullptr);
    return track;
}

// The next frames are the sound's own.
void proveHere(Track &track, const Bytes &whole, int64_t from, int64_t count)
{
    CHECK_SAME(track.position(), from);
    checkBytes(readOn(track, uint64_t(from) + 1, count), slice(whole, track.format().frameBytes(), from, count),
               track.format().frameBytes(), "from there on");
}

} // namespace

TEST(ape_every_level_and_depth_gives_every_sample_and_every_jump)
{
    for (const uint32_t level : { 1000u, 2000u, 3000u, 4000u, 5000u })
        for (const uint32_t bits : { 8u, 16u, 24u, 32u })
            for (const uint32_t channels : { 1u, 2u }) {
                const Case at(nameOf(level, bits, channels));
                const Sound sound = makeSound(bits == 24 ? 96000 : 44100, channels, bits, level < 4000 ? 90000 : 40000);
                prove(sound, sdkPack(sourceOf(sound), int(level)));
            }
}

// Behind silence the usual size of a number is 1, and the first one is as large as a number can be.
TEST(ape_the_largest_numbers_of_32_bit_sound)
{
    for (const uint32_t level : { 1000u, 2000u, 5000u })
        for (const uint32_t channels : { 1u, 2u }) {
            const Case at(nameOf(level, 32, channels));
            Sound sound = makeSound(44100, channels, 32, 9000);
            for (int64_t i = 0; i < 6000; ++i)
                for (uint32_t c = 0; c < channels; ++c)
                    sound.samples[size_t(i) * channels + c] = i % 2000 < 1950 ? 0 : (i / 3 + c) % 2 ? INT32_MIN : INT32_MAX;
            prove(sound, sdkPack(sourceOf(sound), int(level)));
        }
}

TEST(ape_up_to_32_channels_and_the_speakers_a_file_names)
{
    for (const uint32_t bits : { 8u, 16u, 24u, 32u })
        for (const uint32_t channels : { 3u, 4u, 5u, 6u, 7u, 8u, 9u, 32u }) {
            const Case at(nameOf(channels == 6 ? 4000 : 2000, bits, channels));
            const Sound sound = makeSound(48000, channels, bits, channels < 10 ? 20000 : 5000);
            prove(sound, sdkPack(sourceOf(sound), channels == 6 ? 4000 : 2000));
        }
    const uint32_t beside = FrontLeft | FrontRight | SideLeft | SideRight;
    const Sound sound = makeSound(48000, 4, 16, 9000);
    prove(sound, sdkPack(sourceOf(sound), 1000, wavHead(sourceOf(sound), beside)), beside);
    prove(sound, sdkPack(sourceOf(sound), 1000, wavHead(sourceOf(sound))));
}

TEST(ape_floats_keep_every_bit)
{
    for (const uint32_t level : { 1000u, 3000u, 5000u })
        for (const uint32_t channels : { 1u, 2u, 6u }) {
            const Case at(nameOf(level, 32, channels));
            Random random(channels);
            ApeSource source { 48000, channels, 32, {}, true };
            Writer raw;
            for (int64_t i = 0; i < 30000 * int64_t(channels); ++i) {
                const double value = (random.unit() - 0.5) * (i % 7000 < 100 ? 5.0 : i % 9000 < 3000 ? 1e-6 : 1.7);
                // Now and then any bits at all, numbers or not.
                raw.le(i % 1000 < 20 ? 0 : i % 1013 == 0 ? random.next() : std::bit_cast<uint32_t>(float(value)), 4);
            }
            source.raw = raw.data;
            proveExact(sdkPack(source, int(level)), { 48000, channels, usualLayout(channels), SampleType::F32, 32, false }, source.raw);
        }
}

// A checksum of the numbers is right whatever they are taken for, and one bit says what they are. The head of the WAV file
// that lies in the file says it too.
TEST(ape_whole_numbers_and_floats_are_not_taken_for_each_other)
{
    ApeSource source = sourceOf(makeSound(48000, 2, 32, 6000));
    for (const bool isFloat : { false, true })
        for (const uint32_t speakers : { 0u, uint32_t(FrontLeft | FrontRight) }) {
            const Case at(std::string(isFloat ? "floats" : "whole numbers") + (speakers ? ", speakers named" : ""));
            source.isFloat = isFloat;
            const Format format { 48000, 2, usualLayout(2), isFloat ? SampleType::F32 : SampleType::S32, 32, false };
            const Bytes head = wavHead(source, speakers), file = sdkPack(source, 2000, head);
            proveExact(file, format, source.raw);
            const size_t flags = le32(file.data() + 8) + 2;
            Bytes other = file;
            other[flags + 1] ^= 0x10;
            Reason reason;
            CHECK(openTrack(other, reason) == nullptr);
            CHECK(reason.fault == Fault::Unsupported);

            // A head that names neither of the two decides nothing.
            const auto found = std::search(file.begin(), file.end(), head.begin(), head.end());
            CHECK(found != file.end());
            const size_t kind = size_t(found - file.begin()) + (speakers ? 44 : 20);
            proveExact(changed(file, kind, 2, 2), format, source.raw);
        }
}

TEST(ape_whoever_measures_a_file_without_a_wav_head_asks_its_sum_what_its_numbers_are)
{
    ApeSource source = sourceOf(makeSound(48000, 2, 32, 6000));
    const std::atomic<bool> stop { false };
    const auto measured = [&stop](const Bytes &file) {
        MemoryReader reader(file);
        return *measure(reader, 10, stop);
    };
    for (const bool isFloat : { false, true }) {
        const Case at(isFloat ? "floats" : "whole numbers");
        source.isFloat = isFloat;
        const Bytes file = sdkPack(source, 2000);
        const Measurement right = measured(file);
        CHECK(!right.trouble.failed() && right.frames == source.frames());
        CHECK_SAME(right.format.type == SampleType::F32, isFloat);

        Bytes other = file;
        other[le32(file.data() + 8) + 3] ^= 0x10; // the one bit
        Reason reason;
        CHECK(openTrack(other, reason) != nullptr); // whoever plays it cannot know
        const Measurement wrong = measured(other);
        CHECK(wrong.trouble.fault == Fault::Unsupported && wrong.format.rate == 0 && !wrong.loudness && wrong.gaps.empty());
    }
}

TEST(ape_packets_without_numbers_and_with_two_equal_channels)
{
    for (const uint32_t bits : { 8u, 16u, 24u, 32u })
        for (const uint32_t channels : { 1u, 2u }) {
            const Case at(nameOf(2000, bits, channels));
            Sound sound = makeSound(44100, channels, bits, 6000);
            for (int64_t i = 0; i < sound.frames(); ++i) {
                int32_t *frame = &sound.samples[size_t(i) * channels];
                const int64_t packet = i / 1000;
                for (uint32_t c = 0; c < channels; ++c)
                    frame[c] = packet == 0 || packet == 3 ? 0 : packet == 1 ? frame[0] : packet == 4 && c == 0 ? 0 : frame[c];
            }
            const ApeShape shape { .perPacket = 1000 };
            const std::vector<Bytes> packets = sdkPackets(sourceOf(sound), shape);
            int special = 0;
            for (const Bytes &packet : packets)
                special += packet[0] >> 7;
            CHECK(bits != 16 || special >= (channels == 2 ? 3 : 2)); // the SDK makes use of it at this depth only
            prove(sound, makeApe(sourceOf(sound), shape, packets));
            if (bits <= 24) // and we at every one
                prove(sound, makeApe(sourceOf(sound), shape, ownPackets(sourceOf(sound), shape)));
        }
}

TEST(ape_packets_begin_anywhere_inside_a_word)
{
    const Sound sound = makeSound(44100, 2, 16, 20000);
    for (size_t between = 1; between < 4; ++between) {
        const Case at(std::to_string(between) + " bytes between them");
        const ApeShape shape { .perPacket = 1500, .between = between };
        prove(sound, makeApe(sourceOf(sound), shape, sdkPackets(sourceOf(sound), shape)));
    }
    const Sound longer = makeSound(44100, 1, 8, kShort * 5 + 7);
    const Bytes file = sdkPack(sourceOf(longer), 1000);
    int inside = 0;
    for (const Mark &mark : apeMarks(file))
        inside += (mark.at - apeMarks(file)[0].at) % 4 != 0;
    CHECK(inside > 0); // in the encoder's own files too
    prove(longer, file);
}

TEST(ape_the_longest_packets)
{
    const Sound sound = makeSound(44100, 1, 16, kShort * 16 + 5000);
    const Bytes file = sdkPack(sourceOf(sound), 5000);
    CHECK_SAME(apeMarks(file).size(), size_t(3));
    checkBytes(unpacked(file), sound.stored(), 2, "the whole track");
    proveJumps(file, sound.stored(), 0);
}

// The SDK writes one version only. The files of the others come from the tests' own encoder, and the SDK's decoder has to
// find in them what went in.
TEST(ape_older_versions_as_the_sdk_reads_them)
{
    for (const uint32_t version : { 3930u, 3940u, 3950u, 3970u, 3980u })
        for (const uint32_t level : { 1000u, 2000u, 3000u, 4000u, 5000u })
            for (const uint32_t bits : { 8u, 16u, 24u })
                for (const uint32_t channels : { 1u, 2u }) {
                    if (level == 5000 && version < 3950)
                        continue; // there was no such level
                    const Case at("version " + std::to_string(version) + ", " + nameOf(level, bits, channels));
                    const bool twoPackets = version < 3950 && level == 2000;
                    const Sound sound = makeSound(44100, channels, bits, twoPackets ? kShort + 5000 : 7000, version + level);
                    ApeShape shape { .version = version, .level = level, .perPacket = 3000 };
                    shape.peak = channels == 2, shape.counted = bits != 16;
                    if (bits == 24)
                        shape.head = wavHead(sourceOf(sound));
                    std::vector<Bytes> packets = ownPackets(sourceOf(sound), shape);
                    const Bytes file = makeApe(sourceOf(sound), shape, packets);
                    Bytes raw;
                    CHECK(sdkUnpack(file, raw));
                    checkBytes(raw, sourceOf(sound).raw, sourceOf(sound).frameBytes(), "the SDK's own decoder");
                    prove(sound, file);
                    for (Bytes &packet : packets) // the encoders of that time left out the last zeros
                        packet.resize(packet.size() - 3);
                    prove(sound, makeApe(sourceOf(sound), shape, packets));
                }
}

// From 2019 to 2022 24 bit sound was computed a little differently, and nothing in a file says so.
TEST(ape_24_bit_sound_of_2019_to_2022)
{
    for (const uint32_t level : { 1000u, 2000u, 3000u, 4000u, 5000u })
        for (const uint32_t channels : { 1u, 2u }) {
            const Case at(nameOf(level, 24, channels));
            const Sound sound = makeSound(96000, channels, 24, 12000);
            const ApeShape usual { .level = level, .perPacket = 2000 };
            ApeShape other = usual;
            other.wide = true;
            std::vector<Bytes> packets = ownPackets(sourceOf(sound), other);
            const std::vector<Bytes> plain = ownPackets(sourceOf(sound), usual);
            CHECK(packets != plain); // this sound shows the difference
            Bytes raw;
            CHECK(sdkUnpack(makeApe(sourceOf(sound), other, packets), raw));
            checkBytes(raw, sourceOf(sound).raw, sourceOf(sound).frameBytes(), "the SDK's own decoder");
            prove(sound, makeApe(sourceOf(sound), other, packets));
            CHECK(sdkUnpack(makeApe(sourceOf(sound), usual, plain), raw));
            prove(sound, makeApe(sourceOf(sound), usual, plain));
            for (size_t i = 0; i < packets.size(); i += 2) // each packet finds its own way
                packets[i] = plain[i];
            prove(sound, makeApe(sourceOf(sound), usual, packets));
        }
}

TEST(ape_what_stands_around_the_sound)
{
    const Sound sound = makeSound(44100, 2, 16, 20000);
    const ApeSource source = sourceOf(sound);
    const Bytes tag = apeTag({ "TITLE=" + std::string(300, 'x') }), oldTag = Writer().text("TAG").bytes(Bytes(125, 'w')).data;
    for (const uint32_t version : { 3950u, 3990u }) {
        const Case at("version " + std::to_string(version));
        ApeShape shape { .version = version, .perPacket = 3000, .spare = 9 };
        shape.head = wavHead(source);
        shape.head.insert(shape.head.end() - 8, 5000, uint8_t('j'));
        const Bytes file = makeApe(source, shape, version == 3990 ? sdkPackets(source, shape) : ownPackets(source, shape));
        prove(sound, file);
        prove(sound, Writer().bytes(id3Tag(4, { textFrame("NAME=text") })).bytes(file).bytes(tag).bytes(oldTag).data);
        prove(sound, Writer().bytes(file).bytes(oldTag).data);
        prove(sound, Writer().bytes(file).bytes(Bytes(700, 'z')).bytes(tag).data); // the rest of the WAV file
    }
    prove(sound, sdkPack(source, 2000, wavHead(source), Bytes(1001, 'z')));
    // Its first place is wrong, or the length of the WAV file's head: one of them is enough.
    ApeShape shape { .perPacket = 3000 };
    shape.head = wavHead(source);
    const Bytes file = makeApe(source, shape, sdkPackets(source, shape));
    prove(sound, changed(file, 76, 5, 4));
    prove(sound, changed(file, 20, shape.head.size() + 12, 4));
}

TEST(ape_a_damaged_packet_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    for (const uint32_t bits : { 16u, 24u }) {
        const Case at(std::to_string(bits) + " bit");
        const Sound sound = makeLoud(44100, 2, bits, 50000);
        const Bytes file = inPackets(sound, 4000);
        proveGaps(file, sound.stored(), apeMarks(file), { .gone = false }); // cut out it would make the whole table wrong
    }
    // One wrong bit, which nothing but the checksum tells: in the checksum itself, in the first numbers and in the last.
    const Sound sound = makeLoud(44100, 2, 16, 50000);
    const Bytes good = inPackets(sound, 4000);
    const std::vector<Mark> marks = apeMarks(good);
    for (const size_t place : { size_t(3), size_t(6), marks[6].at - marks[5].at - 20 }) {
        const Case at("a bit in byte " + std::to_string(place));
        Bytes broken = good;
        broken[marks[0].at + ((marks[5].at - marks[0].at + place) ^ 3)] ^= 1;
        Reason reason;
        const auto track = openTrack(broken, reason);
        const Bytes got = readOn(*track);
        CHECK(track->gaps() == std::vector<Gap>({ { marks[5].frame, 4000, true } }));
        checkBridged(*track, got, sound.stored());
    }
    const Sound longer = makeLoud(8000, 1, 16, 8000 * 13);
    const Bytes file = inPackets(longer, 1000);
    proveLimit(file, longer.stored(), apeMarks(file));
}

TEST(ape_one_lost_packet_never_ends_a_song_however_long_it_is)
{
    const Sound sound = makeLoud(8000, 1, 16, kShort * 4 + 20000); // nine seconds each
    const Bytes file = sdkPack(sourceOf(sound), 2000);
    const std::vector<Mark> marks = apeMarks(file);
    Reason reason;
    const Bytes broken = destroyed(file, marks[1].at + 100, marks[2].at - 100);
    const auto track = openTrack(broken, reason);
    const Bytes got = readOn(*track);
    CHECK(!track->ending().failed());
    CHECK_SAME(got.size(), sound.stored().size());
    CHECK(track->gaps() == std::vector<Gap>({ { kShort, kShort, true } }));
    checkBridged(*track, got, sound.stored());
    proveGapsAgain(broken, got, sound.stored(), track->gaps());

    const auto over = openTrack(destroyed(file, marks[1].at + 100, marks[3].at - 100), reason); // two of them do
    CHECK_SAME(int64_t(readOn(*over).size() / 2), kShort);
    CHECK(over->ending().fault == Fault::Damaged && over->gaps().empty());
}

TEST(ape_a_wrong_place_in_the_table_costs_one_packet)
{
    const Sound sound = makeLoud(44100, 2, 16, 50000);
    const Bytes file = inPackets(sound, 4000);
    const std::vector<Mark> marks = apeMarks(file);
    for (const uint64_t place : { uint64_t(0), uint64_t(0xFFFFFFFF), uint64_t(marks[2].at), uint64_t(marks[8].at),
                                  uint64_t(marks[8].at + 2), uint64_t(marks[5].at + 1), uint64_t(marks[4].at + 1001) }) {
        const Case at("place " + std::to_string(place) + " instead of " + std::to_string(marks[5].at));
        const Bytes broken = changed(file, 76 + 4 * 5, place, 4);
        Reason reason;
        const auto track = openTrack(broken, reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        CHECK_SAME(got.size(), sound.stored().size());
        CHECK(track->gaps() == std::vector<Gap>({ { marks[5].frame, 4000, true } }));
        checkBridged(*track, got, sound.stored());
    }
}

TEST(ape_cut_and_damaged_files_play_what_is_good_and_say_why_they_end)
{
    const Sound sound = makeSound(44100, 2, 16, 50000);
    for (const uint32_t level : { 1000u, 4000u }) {
        const Case at("level " + std::to_string(level));
        const Bytes file = inPackets(sound, 4000, level);
        proveCuts(file, sound.stored());
        proveDamage(file, sound.stored(), 76, 2 * 4000);
    }
    for (const uint32_t version : { 3950u, 3990u }) {
        const Case at("version " + std::to_string(version));
        const int64_t perPacket = version == 3950 ? 4 * kShort : 4000, length = version == 3950 ? 4 * kShort + 9000 : 50000;
        const Sound two = makeLoud(44100, 1, 8, length); // a silent packet would be hardly longer than its head
        const ApeShape shape { .version = version, .level = 1000, .perPacket = perPacket };
        const std::vector<Bytes> packets = version == 3950 ? ownPackets(sourceOf(two), shape) : sdkPackets(sourceOf(two), shape);
        const Bytes file = makeApe(sourceOf(two), shape, packets);
        const size_t last = file.size() - packets.back().size(); // where the last one begins, or up to three bytes behind it
        for (const size_t left : { packets.back().size() / 2, size_t(5), size_t(0) }) {
            const Case one(std::to_string(left) + " bytes of the last packet");
            Reason reason;
            const auto track = openTrack(Bytes(file.begin(), file.begin() + ptrdiff_t(last + left)), reason);
            CHECK(track != nullptr);
            CHECK_SAME(int64_t(readOn(*track).size() / 2), int64_t(packets.size() - 1) * perPacket);
            // Before 3.98 a file does not say how long its sound is, so all that is known is that the last packet is broken.
            const Fault told = version == 3950 && left > 5 ? Fault::Damaged : Fault::CutShort;
            CHECK_SAME(std::string(faultName(track->ending().fault)), std::string(faultName(told)));
            CHECK_SAME(track->frames(), length);
        }
    }
}

TEST(ape_what_cannot_be_played_is_refused_with_a_reason)
{
    const Sound sound = makeSound(44100, 2, 16, 9000);
    const Bytes file = inPackets(sound, 3000);
    const struct {
        const char *what;
        size_t at;
        uint64_t value;
        int bytes;
        Fault fault;
    } rows[] = {
        { "version 3.92", 4, 3920, 2, Fault::Unsupported }, { "a version nobody knows", 4, 4100, 2, Fault::Unsupported },
        { "never finished", 64, 0, 4, Fault::Damaged },     { "no length of a packet", 56, 0, 4, Fault::Damaged },
        { "too long packets", 56, 10000001, 4, Fault::Damaged }, { "a last packet too long", 60, 3001, 4, Fault::Damaged },
        { "no channel", 70, 0, 2, Fault::Unsupported },     { "33 channels", 70, 33, 2, Fault::Unsupported },
        { "no rate", 72, 0, 4, Fault::Unsupported },        { "12 bit", 68, 12, 2, Fault::Damaged },
        { "no level", 52, 0, 2, Fault::Damaged },           { "half a level", 52, 2500, 2, Fault::Damaged },
        { "level 6000", 52, 6000, 2, Fault::Damaged },      { "a short description", 8, 51, 4, Fault::Damaged },
        { "a head behind the end", 8, 0xFFFFFFFF, 4, Fault::Damaged },
    };
    for (const auto &row : rows) {
        const Case at(row.what);
        Reason reason;
        CHECK(openTrack(changed(file, row.at, row.value, row.bytes), reason) == nullptr);
        CHECK_SAME(std::string(faultName(reason.fault)), std::string(faultName(row.fault)));
        CHECK(!reason.text.empty());
    }
    Reason reason;
    CHECK(openTrack(Bytes(file.begin(), file.begin() + 40), reason) == nullptr);
    CHECK(reason.fault == Fault::Damaged);
    const ApeShape early { .version = 3930 };
    const Bytes oldest = makeApe(sourceOf(sound), early, ownPackets(sourceOf(sound), early));
    CHECK(openTrack(oldest, reason) != nullptr);
    CHECK(openTrack(changed(oldest, 4, 3920, 2), reason) == nullptr);
    CHECK(reason.fault == Fault::Unsupported);
}

TEST(ape_a_packet_promises_no_more_than_it_has_room_for)
{
    const Sound sound = makeSound(44100, 2, 16, 3000);
    const std::vector<Bytes> packets = sdkPackets(sourceOf(sound), { .perPacket = 3000 });
    Contents contents;
    contents.format = sound.format();
    contents.setup = Writer().le(3990, 2).le(2000, 2).data;
    const auto codec = makeCodec(CodecId::Ape);
    CHECK(!codec->open(contents).failed());
    Packet packet;
    packet.data = packets[0];
    Block block;
    for (const int64_t frames : { int64_t(3000), int64_t(2999), int64_t(3001), int64_t(10000000) }) {
        const Case at(std::to_string(frames) + " frames");
        packet.frames = frames;
        CHECK_SAME(codec->decode(packet, block).failed(), frames != 3000);
        CHECK_SAME(block.frames, frames == 3000 ? 3000u : 0u);
        CHECK(block.bytes.capacity() < 1000000);
    }
}

TEST(ape_files_of_more_than_4_gigabytes)
{
    const Sound sound = makeSound(44100, 2, 16, 4 * 5000 - 100);
    const ApeShape shape { .perPacket = 5000 };
    const std::vector<Bytes> packets = sdkPackets(sourceOf(sound), shape);
    const Bytes file = makeApe(sourceOf(sound), shape, packets);
    const std::vector<Mark> marks = apeMarks(file);
    // The same packets, a gigabyte and a half apart. The table has only the lowest 32 bits of each place.
    const uint64_t apart = uint64_t(3) << 29, bytes = marks[0].at + 3 * apart + packets[3].size();
    Bytes head(file.begin(), file.begin() + ptrdiff_t(marks[0].at));
    head = changed(head, 24, bytes - marks[0].at, 8);
    std::map<uint64_t, Bytes> pieces;
    for (size_t i = 0; i < packets.size(); ++i) {
        head = changed(head, 76 + 4 * i, (marks[0].at + i * apart) & 0xFFFFFFFF, 4);
        pieces[marks[0].at + i * apart] = Bytes(file.begin() + ptrdiff_t(marks[i].at), file.begin() + ptrdiff_t(marks[i + 1].at));
    }
    pieces[0] = head;
    Reason reason;
    const auto track = Track::open(std::make_unique<HollowReader>(pieces, bytes), reason);
    CHECK(track != nullptr);
    const Bytes whole = sound.stored();
    checkBytes(readOn(*track), whole, 4, "the whole track");
    CHECK(!track->ending().failed());
    for (const int64_t place : { 17000, 1, 12000, 9999 }) {
        track->seek(place);
        proveHere(*track, whole, place, 2500);
    }
}

TEST(ape_a_length_beyond_all_numbers_does_not_end_the_song_early)
{
    // Its head claims more packets than there ever were. Counted for a device of another rate their frames run over the end
    // of the numbers, and the song would be over at once, but only if another one waits for its end.
    const Sound sound = makeLoud(11025, 1, 16, int64_t(1) << 21), other = makeLoud(44100, 2, 16, 44100, 2);
    const ApeShape shape { .level = 1000, .perPacket = sound.frames() };
    const Bytes file = changed(makeApe(sourceOf(sound), shape, ownPackets(sourceOf(sound), shape)), 64, 0xFFFFFFFF, 4);
    Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    CHECK_SAME(track->frames(), kFarthest);
    Player player({ 96000, 2, usualLayout(2), SampleType::F32, 32, false });
    player.track(file, 1);
    player.next(makeWav(other), 2, 1);
    player.send(Kind::Play);
    player.run(96000 / 20);
    CHECK_SAME(player.state().track, uint64_t(1));
    CHECK(ended(player.state()).empty());
}

TEST(ape_a_jump_inside_the_packet_that_is_there_costs_nothing)
{
    const Sound sound = makeSound(44100, 2, 16, kShort * 2 + 9000);
    const Bytes file = sdkPack(sourceOf(sound), 2000), whole = sound.stored();
    size_t count = 0;
    const auto track = openCounted(file, count);
    track->seek(40000);
    proveHere(*track, whole, 40000, 3000);
    const size_t before = count;
    for (const int64_t place : { int64_t(0), int64_t(60000), int64_t(1), kShort - 441 - 3000, int64_t(39999), int64_t(43000) }) {
        const Case at("jump to " + std::to_string(place));
        track->seek(place);
        proveHere(*track, whole, place, 3000);
        CHECK_SAME(count, before);
    }
    // Behind the end of the song too, and what follows is right.
    track->seek(kShort * 2 + 5000);
    proveHere(*track, whole, kShort * 2 + 5000, 4000);
    CHECK(track->ended());
    const size_t atTheEnd = count;
    track->seek(kShort * 2 + 100);
    CHECK(!track->ended());
    proveHere(*track, whole, kShort * 2 + 100, 8900);
    CHECK(track->ended() && !track->ending().failed());
    CHECK_SAME(count, atTheEnd);
    track->seek(100);
    proveHere(*track, whole, 100, kShort * 2);
}

TEST(ape_a_long_packet_is_unpacked_in_small_steps)
{
    const Sound sound = makeSound(44100, 2, 16, kShort * 2 + 9000);
    const Bytes file = sdkPack(sourceOf(sound), 2000), whole = sound.stored();
    const auto stepsOf = [](Track &track, int most = 1000) {
        int steps = 0;
        while (steps < most && track.prepare(4096))
            ++steps;
        return steps;
    };
    size_t count = 0;
    auto track = openCounted(file, count);
    const int all = stepsOf(*track);
    CHECK(all >= 20 && all < 1000);
    const size_t before = count;
    proveHere(*track, whole, 0, 4096);
    CHECK_SAME(count, before); // it was all there
    CHECK_SAME(stepsOf(*track), 0); // and more

    // Another place inside the packet that is begun: it is not begun again. Any other place: it is left alone.
    for (const int64_t place : { int64_t(70000), kShort + 500, int64_t(0) }) {
        const Case at("jump to " + std::to_string(place));
        track = openCounted(file, count);
        CHECK_SAME(stepsOf(*track, 10), 10);
        track->seek(place);
        CHECK_SAME(stepsOf(*track), place < kShort ? all - 10 : all);
        proveHere(*track, whole, place, 9000);
        track->seek(20000);
        proveHere(*track, whole, 20000, 9000);
    }

    // In a quiet moment the next packet is unpacked while the one before it is heard.
    track = openCounted(file, count);
    proveHere(*track, whole, 0, 1000);
    int ahead = 0;
    while (track->readAhead())
        ++ahead;
    CHECK(ahead >= 20);
    const size_t then = count;
    track->seek(100); // back and on again: what is prepared stays
    proveHere(*track, whole, 100, kShort + 20000);
    CHECK_SAME(count, then);
    proveHere(*track, whole, kShort + 20100, kShort);
}

TEST(ape_how_fast_it_is)
{
    if (effort() > 100)
        return; // not in the build that checks every access
    double least = 1e9;
    for (const uint32_t level : { 1000u, 2000u, 3000u, 4000u, 5000u })
        for (const uint32_t bits : { 16u, 24u, 32u }) {
            const Sound sound = makeSound(44100, 2, bits, 44100 * 6);
            const Bytes file = sdkPack(sourceOf(sound), int(level));
            Reason reason;
            const auto track = openTrack(file, reason);
            const auto began = std::chrono::steady_clock::now();
            readOn(*track);
            const double times = 6.0 / std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count();
            const double packet = double(kShort * (level == 5000 ? 16 : level == 4000 ? 4 : 1)) / 44100;
            char text[120];
            std::snprintf(text, sizeof text, "%u at %u bit: %.0f times as fast as it plays, a packet of %.1f s in %.0f ms", level, bits,
                          times, packet, 1000 * packet / times);
            note(text);
            least = std::min(least, times);
        }
    CHECK(least > 5);
}

TEST(ape_broken_files_harm_nobody)
{
    const Sound small = makeSound(44100, 2, 16, 6000), deep = makeSound(48000, 1, 24, 3000), round = makeSound(48000, 6, 16, 2000);
    survive(inPackets(small, 1500), 7000);
    survive(inPackets(deep, 700, 5000), 3500);
    survive(inPackets(round, 700, 1000), 2500);
    const ApeSource wide = sourceOf(makeSound(48000, 2, 32, 2500));
    survive(sdkPack(wide, 3000, wavHead(wide)), 3000);
    ApeShape shape { .version = 3940 };
    shape.head = wavHead(sourceOf(small));
    survive(makeApe(sourceOf(small), shape, ownPackets(sourceOf(small), shape)), 7000);
}
