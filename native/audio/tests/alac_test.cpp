// Apple Lossless from Apple's own encoder, in MP4 files (mp4.h).
#include <ALACBitUtilities.h>
#include <ALACEncoder.h>
#include <aglib.h>
#include <dplib.h>

#include <atomic>
#include <ctime>

#include "../src/base/bytes.h"
#include "../src/measure.h"
#include "mp4.h"

using namespace srpss_audio;
using namespace test;

namespace {

// Where each channel of Apple's order belongs in ours, and the speakers.
const std::vector<std::vector<size_t>> kPlace {
    {}, { 0 }, { 0, 1 }, { 2, 0, 1 }, { 2, 0, 1, 3 }, { 2, 0, 1, 3, 4 }, { 2, 0, 1, 4, 5, 3 }, { 2, 0, 1, 5, 6, 4, 3 },
    { 2, 6, 7, 0, 1, 4, 5, 3 }
};

Format formatOf(const Sound &sound)
{
    Format format = sound.format();
    if (sound.channels == 4)
        format.layout = FrontLeft | FrontRight | FrontCenter | BackCenter;
    if (sound.channels == 8)
        format.layout = 0xFF; // front, centre, subwoofer, back, and two between front and centre
    return format;
}

// The bits in front of a packet's first element: 1 plain numbers, 6 whole bytes split off, 8 it says its length.
uint32_t flagsOf(const Bytes &packet) { return (be32(packet.data()) >> 9) & 15; }

Packed encode(const Sound &sound, uint32_t frameSize = 4096, bool fast = false)
{
    const uint32_t width = (sound.bits + 7) / 8;
    AudioFormatDescription in = {}, out = {};
    in.mSampleRate = out.mSampleRate = sound.rate;
    in.mChannelsPerFrame = out.mChannelsPerFrame = sound.channels;
    in.mFormatID = kALACFormatLinearPCM;
    in.mFormatFlags = kALACFormatFlagIsSignedInteger | kALACFormatFlagIsPacked;
    in.mBytesPerPacket = in.mBytesPerFrame = width * sound.channels;
    in.mFramesPerPacket = 1;
    in.mBitsPerChannel = sound.bits;
    out.mFormatID = kALACFormatAppleLossless;
    out.mFormatFlags = sound.bits == 16 ? 1 : sound.bits == 20 ? 2 : sound.bits == 24 ? 3 : 4;
    out.mFramesPerPacket = frameSize;
    ALACEncoder encoder;
    encoder.SetFrameSize(frameSize);
    encoder.SetFastMode(fast);
    CHECK_SAME(encoder.InitializeEncoder(out), 0);

    Packed packed;
    for (int64_t at = 0; at < sound.frames(); at += frameSize) {
        const auto frames = uint32_t(std::min<int64_t>(sound.frames() - at, frameSize));
        Writer raw;
        for (uint32_t i = 0; i < frames; ++i)
            for (uint32_t c = 0; c < sound.channels; ++c)
                raw.le(uint32_t(sound.samples[size_t(at + i) * sound.channels + kPlace[sound.channels][c]]) << (width * 8 - sound.bits), int(width));
        Bytes packet(size_t(frameSize) * sound.channels * 5 + 1000);
        auto n = int32_t(raw.data.size());
        CHECK_SAME(encoder.Encode(in, out, raw.data.data(), packet.data(), &n), 0);
        packet.resize(size_t(n));
        packed.packets.push_back(packet);
        packed.frames.push_back(frames);
    }
    uint32_t size = encoder.GetMagicCookieSize(sound.channels);
    packed.config.resize(size);
    encoder.GetMagicCookie(packed.config.data(), &size);
    return packed;
}

void prove(const Sound &sound, const Bytes &file) { proveExact(file, formatOf(sound), sound.stored()); }

const AddFileKind alacFiles({ "ALAC", [](const Sound &sound, const std::vector<std::string> &notes) {
    return makeMp4(encode(sound), sound, { .tablesFirst = true, .notes = notes });
} });

// The codec alone, on one packet.
bool isDamaged(Codec &codec, const Bytes &packet)
{
    Packet given;
    given.data = packet;
    Block block;
    return codec.decode(given, block).fault == Fault::Damaged;
}

std::unique_ptr<Codec> codecFor(const Packed &packed)
{
    Contents contents;
    contents.setup = packed.config;
    auto codec = makeCodec(CodecId::Alac);
    CHECK(!codec->open(contents).failed());
    return codec;
}

} // namespace

TEST(alac_every_depth_and_channel_count_gives_every_sample_and_every_jump)
{
    for (const uint32_t bits : { 16u, 20u, 24u, 32u }) {
        int plain = 0, coded = 0;
        for (uint32_t channels = 1; channels <= 8; ++channels) {
            const Case at(std::to_string(bits) + " bit, " + std::to_string(channels) + " channels");
            const Sound sound = makeSound(bits == 16 ? 44100 : 192000, channels, bits, 90000);
            const Packed packed = encode(sound);
            for (const Bytes &packet : packed.packets)
                ++(flagsOf(packet) & 1 ? plain : coded);
            prove(sound, makeMp4(packed, sound));
        }
        CHECK(plain > 0 && coded > 0); // both kinds of packet were there
    }
}

TEST(alac_every_frame_size_and_both_ways_to_encode)
{
    for (const uint32_t size : { 64u, 100u, 255u, 1024u, 4095u, 4096u, 16384u, 100000u })
        for (const uint32_t bits : { 16u, 24u })
            for (const bool fast : { false, true }) {
                const Case at(std::to_string(size) + " frames, " + std::to_string(bits) + (fast ? " bit, fast" : " bit"));
                const Sound sound = makeSound(48000, 2, bits, 33333);
                prove(sound, makeMp4(encode(sound, size, fast), sound));
            }
    for (const int64_t length : { 1, 2, 9, 63, 4096, 4097 }) { // a packet of one frame, and of just not more than one packet
        const Case at("a sound of " + std::to_string(length));
        const Sound sound = makeSound(48000, 2, 16, length);
        prove(sound, makeMp4(encode(sound), sound));
    }
}

// Apple's encoder uses few of the format's tools. Here every one is used, in every mixture: packets are put together by
// hand from Apple's own parts.
TEST(alac_every_tool_of_the_format)
{
    Random random(21);
    const auto pick = [&](std::initializer_list<uint32_t> values) { return values.begin()[random.below(int64_t(values.size()))]; };
    for (int round = 0; round < 60; ++round) {
        const uint32_t bits = pick({ 16, 20, 24, 32 }), channels = pick({ 1, 2, 3 }), most = pick({ 32, 500, 4096 });
        const uint32_t history = pick({ 10, 40, 80 }), start = pick({ 0, 10, 255 }), limit = pick({ 4, 10, 14, 16 });
        const Case at("round " + std::to_string(round) + ": " + std::to_string(bits) + " bit, " + std::to_string(channels) + " channels");
        const Sound sound = makeSound(44100, channels, bits, most * 9 + random.below(most), uint64_t(round));
        Packed packed;
        packed.config = Writer().be(most, 4).be(0, 1).be(bits, 1).be(history, 1).be(start, 1).be(limit, 1).be(channels, 1).be(255, 2)
                            .be(0, 8).be(44100, 4).data;
        for (int64_t begin = 0; begin < sound.frames(); begin += most) {
            const auto frames = uint32_t(std::min<int64_t>(sound.frames() - begin, most));
            Bytes bytes(size_t(most) * channels * 8 + 4000);
            BitBuffer out;
            BitBufferInit(&out, bytes.data(), uint32_t(bytes.size()));
            const auto put = [&](uint32_t value, uint32_t n) { BitBufferWrite(&out, n < 32 ? value & ((1u << n) - 1) : value, n); };
            for (uint32_t channel = 0; channel < channels;) {
                // Something that is not sound may stand before every element.
                if (const int64_t kind = random.below(4); kind == 0) {
                    const auto n = uint32_t(random.below(270));
                    put(ID_FIL, 3), put(n < 15 ? n : 15, 4);
                    if (n >= 15)
                        put(n - 15 + 1, 8);
                    for (uint32_t i = 0; i < n; ++i)
                        put(uint32_t(random.next()), 8);
                } else if (kind == 1) {
                    const auto n = uint32_t(random.below(400));
                    const bool aligned = random.below(2) != 0;
                    put(ID_DSE, 3), put(3, 4), put(aligned, 1), put(n < 255 ? n : 255, 8);
                    if (n >= 255)
                        put(n - 255, 8);
                    if (aligned)
                        BitBufferByteAlign(&out, 1);
                    for (uint32_t i = 0; i < n; ++i)
                        put(uint32_t(random.next()), 8);
                }
                const uint32_t width = channel + 2 <= channels && random.below(3) ? 2 : 1;
                const auto sample = [&](uint32_t i, uint32_t c) {
                    return sound.samples[size_t(begin + i) * channels + kPlace[channels][channel + c]];
                };
                const bool plain = random.below(5) == 0, tells = frames != most || random.below(3) == 0;
                const uint32_t lowBits = plain || bits == 16 ? 0 : bits == 32 ? pick({ 8, 16 }) : bits == 24 ? pick({ 0, 8, 16 }) : pick({ 0, 8 });
                put(width == 2 ? ID_CPE : random.below(2) ? ID_SCE : ID_LFE, 3), put(uint32_t(random.below(16)), 4), put(0, 12);
                put((tells ? 8 : 0) | (lowBits / 8) << 1 | (plain ? 1 : 0), 4);
                if (tells)
                    put(frames, 32);
                if (plain) {
                    for (uint32_t i = 0; i < frames; ++i)
                        for (uint32_t c = 0; c < width; ++c)
                            put(uint32_t(sample(i, c)), bits);
                    channel += width;
                    continue;
                }
                const uint32_t codedBits = bits - lowBits + width - 1, mixShift = uint32_t(random.below(8));
                const auto mix = uint32_t(width == 2 ? random.below(std::min(1 << mixShift, 127) + 1) : 0);
                std::vector<int32_t> values[2], errors[2];
                for (auto &one : values)
                    one.resize(most + 40);
                for (uint32_t i = 0; i < frames; ++i) {
                    const int32_t left = sample(i, 0) >> lowBits, right = width == 2 ? sample(i, 1) >> lowBits : 0;
                    const int64_t both = int64_t(mix) * left + ((int64_t(1) << mixShift) - mix) * right;
                    values[0][i] = mix ? int32_t(both >> mixShift) : left;
                    values[1][i] = mix ? left - right : right;
                }
                put(mixShift, 8), put(mix, 8);
                uint32_t speed[2] = {};
                for (uint32_t c = 0; c < width; ++c) {
                    const uint32_t count = pick({ 0, 1, 2, 3, 4, 5, 8, 12, 16, 30, 31 }), shift = 1 + uint32_t(random.below(15));
                    const auto mode = uint32_t(random.below(3) ? 0 : 1 + random.below(15));
                    speed[c] = uint32_t(random.below(8));
                    std::vector<int16_t> weights(32);
                    for (int16_t &weight : weights)
                        weight = int16_t(random.below(1200) - 600);
                    put(mode, 4), put(shift, 4), put(speed[c], 3), put(count, 5);
                    for (uint32_t i = 0; i < count; ++i)
                        put(uint32_t(weights[i]), 16);
                    errors[c].resize(most + 40);
                    pc_block(values[c].data(), errors[c].data(), int32_t(frames), weights.data(), int32_t(count), codedBits, shift);
                    if (mode) {
                        std::vector<int32_t> twice(most + 40);
                        pc_block(errors[c].data(), twice.data(), int32_t(frames), nullptr, 31, codedBits, 0);
                        errors[c].swap(twice);
                    }
                }
                if (lowBits)
                    for (uint32_t i = 0; i < frames; ++i)
                        for (uint32_t c = 0; c < width; ++c)
                            put(uint32_t(sample(i, c)), lowBits);
                for (uint32_t c = 0; c < width; ++c) {
                    AGParamRec rules;
                    uint32_t written = 0;
                    set_ag_params(&rules, start, history * speed[c] / 4, limit, frames, frames, 255);
                    CHECK_SAME(dyn_comp(&rules, errors[c].data(), &out, int32_t(frames), int32_t(codedBits), &written), 0);
                }
                channel += width;
            }
            put(ID_END, 3);
            BitBufferByteAlign(&out, 1);
            bytes.resize(BitBufferGetPosition(&out) / 8);
            packed.packets.push_back(bytes);
            packed.frames.push_back(frames);
        }
        prove(sound, makeMp4(packed, sound, { .units = round % 2 ? 600u : 0u })); // 600: only the last packet knows its length
    }
}

TEST(alac_damaged_packets_are_damaged_and_never_silent)
{
    for (const uint32_t bits : { 16u, 24u }) {
        const Sound sound = makeSound(44100, 2, bits, 4096 * 5);
        const Packed packed = encode(sound);
        const auto codec = codecFor(packed);
        Random random(bits);
        int noticed = 0, tried = 0;
        for (const Bytes &packet : packed.packets) {
            CHECK(!isDamaged(*codec, packet));
            for (size_t keep = 0; keep < packet.size(); keep += 1 + packet.size() / 300) // cut off anywhere
                CHECK(isDamaged(*codec, Bytes(packet.begin(), packet.begin() + ptrdiff_t(keep))));
            Bytes longer = packet;
            longer.resize(packet.size() + 3); // zeros may follow, anything else may not
            CHECK(!isDamaged(*codec, longer));
            longer.back() = 1;
            CHECK(isDamaged(*codec, longer));
            if (flagsOf(packet) & 7)
                continue; // numbers that stand there as they are: nobody can tell that one is wrong
            for (int i = 0; i < 60; ++i, ++tried) {
                Bytes broken = packet;
                uint8_t &byte = broken[size_t(random.below(int64_t(packet.size())))];
                byte = uint8_t(byte ^ (1 << random.below(8)));
                noticed += isDamaged(*codec, broken);
            }
        }
        const Case at(std::to_string(noticed) + " of " + std::to_string(tried) + " noticed");
        // The format has no checksum: a wrong bit is noticed when it moves what lies behind it, and not when it only
        // makes a number wrong.
        CHECK(bits != 16 || (tried > 0 && noticed * 4 > tried));
    }
    // What the format allows and this file does not have: another element where the last one must be, a channel too few.
    const Packed stereo = encode(makeSound(44100, 2, 16, 4096)), mono = encode(makeSound(44100, 1, 16, 4096));
    CHECK(isDamaged(*codecFor(stereo), mono.packets[0]));
    CHECK(isDamaged(*codecFor(mono), stereo.packets[0]));
}

// A list may call a packet as large as the whole file. It is loaded up to what the sound in it could fill at the worst.
TEST(alac_no_more_is_loaded_than_a_packet_can_have)
{
    const Sound sound = makeSound(44100, 2, 16, 20 * 4096);
    const Packed whole = encode(sound);
    const auto heard = [](const Bytes &file, size_t &most) {
        Reason reason;
        const auto track = Track::open(std::make_unique<Asked>(file, most), reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        return std::tuple { got, track->gaps(), track->ending().text };
    };
    for (const size_t one : { size_t(0), size_t(7), size_t(19) }) {
        const Case what("packet " + std::to_string(one));
        Packed large = whole, damaged = whole;
        size_t most = 0, no = 0;
        large.packets[one].resize(size_t(4) << 20);
        std::fill(damaged.packets[one].begin(), damaged.packets[one].end(), uint8_t(0));
        CHECK(heard(makeMp4(large, sound), most) == heard(makeMp4(damaged, sound), no));
        CHECK(most < size_t(1) << 18);
    }
    // What lies behind its end mark is nothing, and a packet may be as large as that.
    Packed long_ = whole;
    long_.packets[7].resize(4096 * 2 * 9 + 60000);
    size_t most = 0;
    CHECK(heard(makeMp4(long_, sound), most) == heard(makeMp4(whole, sound), most));
}

TEST(alac_a_packet_that_claims_more_than_it_holds_costs_no_time)
{
    // A damaged packet of some hundred frames says that it has a million. Whoever wants to stop waits for a packet's end.
    for (const uint32_t bits : { 16u, 24u }) {
        const Case at(std::to_string(bits) + " bit");
        Packed packed = encode(makeSound(44100, 2, bits, 1000));
        std::copy_n(Bytes { 0, 16, 0, 0 }.begin(), 4, packed.config.begin()); // so many may be in a packet
        const auto codec = codecFor(packed);
        const Bytes good = packed.packets.front();
        CHECK(flagsOf(good) & 8); // it says how many it has, behind the first 23 bits
        Bytes claims = good;
        const auto put = [&claims](size_t bit, bool value) {
            claims[bit / 8] = uint8_t((claims[bit / 8] & ~(0x80 >> bit % 8)) | (value ? 0x80 >> bit % 8 : 0));
        };
        for (size_t i = 0; i < 32; ++i)
            put(23 + i, i == 11); // 2^20
        Block block; // one for all packets, as a track has it
        const auto seconds = [&](const Bytes &packet, Fault fault) {
            Packet given;
            given.data = packet;
            std::clock_t from = 0;
            for (int i = 0; i <= 200; ++i) {
                CHECK(codec->decode(given, block).fault == fault);
                if (i == 0)
                    from = std::clock(); // its memory is there from now on
            }
            return double(std::clock() - from) / CLOCKS_PER_SEC;
        };
        const double usual = seconds(good, Fault::None), claimed = seconds(claims, Fault::Damaged);
        note("a good one " + std::to_string(int(usual * 5000)) + ", the damaged one " + std::to_string(int(claimed * 5000)) + " microseconds");
        CHECK(claimed < 20 * usual + 0.05);
    }
}

TEST(alac_a_damaged_packet_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    const Sound sound = makeLoud(44100, 2, 16, 50000), longer = makeLoud(8000, 1, 16, 8000 * 13);
    const Packed packed = encode(sound), more = encode(longer, 1024);
    const Bytes file = makeMp4(packed, sound, { .tablesFirst = true }), second = makeMp4(more, longer, { .tablesFirst = true });
    const std::vector<Mark> marks = marksOf(packed, file);
    proveGaps(file, sound.stored(), marks, { .gone = false });
    proveLimit(second, longer.stored(), marksOf(more, second));

    // The table is wrong about one packet's place: outside the file, and at another packet.
    Bytes place(4);
    for (size_t i = 0; i < 4; ++i)
        place[i] = uint8_t(marks[6].at >> (24 - 8 * i)); // it begins the third piece of five packets and one in turn
    const auto entry = std::search(file.begin(), file.end(), place.begin(), place.end());
    CHECK(entry != file.end());
    for (const uint8_t wrong : { uint8_t(0x7F), uint8_t(0) }) {
        Bytes broken = file;
        broken[size_t(entry - file.begin())] = wrong ? wrong : place[0];
        broken[size_t(entry - file.begin()) + 3] ^= 0x10;
        Reason reason;
        const auto track = openTrack(broken, reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        CHECK_SAME(got.size(), sound.stored().size());
        checkBridged(*track, got, sound.stored());
        CHECK_SAME(track->gaps().size(), size_t(1));
        CHECK_SAME(track->gaps()[0].frame, marks[6].frame);
    }
}

TEST(mp4_tables_of_every_shape)
{
    const Sound sound = makeSound(44100, 2, 16, 70001);
    const Packed packed = encode(sound);
    prove(sound, makeMp4(packed, sound, { .tablesFirst = true }));
    prove(sound, makeMp4(packed, sound, { .longPlaces = true, .otherTrack = true }));
    prove(sound, makeMp4(packed, sound, { .quickTime = true, .perChunk = 1 }));
    prove(sound, makeMp4(packed, sound, { .perChunk = 1000 }));
    prove(sound, makeMp4(packed, sound, { .units = 600 })); // too coarse to say where a packet begins
    proveExact(makeMp4(packed, sound, { .tablesFirst = true, .skipped = 5000 }), formatOf(sound), slice(sound.stored(), 4, 5000, 70001));
}

TEST(the_hash_of_a_song_is_of_all_its_packets_whatever_is_left_out_of_it)
{
    const Sound sound = makeSound(44100, 2, 16, 70001);
    const Packed packed = encode(sound);
    Digest all;
    for (const Bytes &packet : packed.packets)
        all.add(packet.data(), packet.size());
    const Digest::Value wanted = all.finish();
    const std::atomic<bool> goOn { false };
    for (const Shape &shape : { Shape { .tablesFirst = true }, Shape { .skipped = 5000 }, Shape { .skipped = 1000, .kept = 20000, .clock = 44100 } }) {
        MemoryReader reader(makeMp4(packed, sound, shape));
        const auto found = measure(reader, 10, goOn);
        CHECK(found && found->packets == wanted);
        CHECK_SAME(found->frames, shape.kept ? shape.kept : sound.frames() - shape.skipped);
    }
}

TEST(mp4_says_in_a_box_how_loud_it_is)
{
    const Sound sound = makeSound(44100, 2, 16, 9000);
    const Packed packed = encode(sound);
    // The highest sample stands there in 32nds of a dB below 20, a loudness in quarters above -57.75.
    const auto level = [](const char *name, uint64_t highest, const std::vector<std::pair<int, int>> &measured, bool later) {
        Writer out;
        out.be(later, 1).be(0, 3);
        if (later)
            out.be(1, 1).be(0, 1); // a count and the number of an equalizer
        out.be(0, 2).be(highest << 12, 3).be(0, 1).be(measured.size(), 1);
        for (const auto &[method, value] : measured)
            out.be(uint64_t(method), 1).be(uint64_t(value), 1).be(0, 1);
        return box(name, out.data);
    };
    const auto told = [&](const Bytes &boxes, const std::vector<std::string> &notes = {}) {
        const Bytes file = makeMp4(packed, sound, { .tablesFirst = true, .notes = notes, .loudness = box("ludt", boxes) });
        prove(sound, file);
        survive(file, 9000);
        Reason reason;
        return openTrack(file, reason)->loudness();
    };
    using Source = Loudness::Source;
    for (const bool later : { false, true }) {
        const Case at(later ? "the later version" : "the first version");
        std::vector<std::pair<int, int>> measured { { 1, 175 }, { 2, 100 } }; // the whole sound's, and that of its speech
        if (later)
            std::swap(measured[0], measured[1]);
        const Loudness both = told(joined({ level("tlou", 832, measured, later), level("alou", 640, { { 2, 167 } }, later) }));
        CHECK(both.track.source == Source::Box && both.track.gain == -4.0 && std::abs(both.track.peak - 0.501187) < 1e-6);
        CHECK(both.album.source == Source::Box && both.album.gain == -2.0 && both.album.peak == 1.0);
    }
    const Loudness one = told(level("alou", 832, { { 1, 175 } }, false), { "REPLAYGAIN_TRACK_GAIN=-3 dB" });
    CHECK(one.track.source == Source::ReplayGain && one.track.gain == -3.0 && one.track.peak == 0.0);
    CHECK(one.album.source == Source::Box && one.album.gain == -4.0);
    CHECK(told(level("tlou", 832, {}, false)) == Loudness {}); // nothing was measured
}

TEST(mp4_what_cannot_be_played_is_refused_with_a_reason)
{
    const Sound sound = makeSound(44100, 2, 16, 9000);
    const Packed packed = encode(sound);
    const auto refused = [&](const Bytes &file, Fault fault) {
        Reason reason;
        CHECK(openTrack(file, reason) == nullptr);
        CHECK_SAME(faultName(reason.fault), std::string(faultName(fault)));
        CHECK(!reason.text.empty());
    };
    refused(makeMp4(packed, sound, { .kind = "ac-3" }), Fault::Unsupported);
    refused(makeMp4(packed, sound, { .kind = "drms" }), Fault::Unsupported);
    const Bytes type = box("ftyp", Writer().text("M4A ").be(0, 4).data);
    refused(joined({ type, box("moov", box("mvhd", Bytes(100, 0))) }), Fault::Unsupported);
    refused(joined({ type, box("mdat", Bytes(5000, 1)) }), Fault::Damaged);
    // A rate that nobody plays, and an edit whose length cannot even be counted at it.
    Packed wild = packed;
    std::fill_n(wild.config.end() - 4, 4, uint8_t(0xFF));
    refused(makeMp4(wild, sound, { .units = 1, .kept = int64_t(0xFFFFFFFF) * 44100, .clock = 1 }), Fault::Unsupported);
    // Made for streaming: the list is empty, and the packets are told with each piece.
    Bytes movie = makeMovie({ packed.config, {}, {} }, sound, {}, 0);
    movie = box("moov", joined({ Bytes(movie.begin() + 8, movie.end()), box("mvex", Bytes(8, 0)) }));
    refused(joined({ type, movie, box("moof", Bytes(16, 0)) }), Fault::Unsupported);
}

TEST(alac_one_wrong_bit_in_a_packet_of_one_channel_changes_no_other_packet)
{
    constexpr int64_t kFrames = 1024;
    const Sound sound = makeLoud(44100, 1, 16, 5 * kFrames);
    const Packed packed = encode(sound, uint32_t(kFrames));
    const Bytes whole = sound.stored();
    const size_t bits = packed.packets[2].size() * 8;
    int told = 0, unnoticed = 0;
    // Every bit of what stands before the numbers (the predictor and its weights), and some of the numbers.
    for (size_t bit = 0; bit < bits; bit += bit < 600 ? 1 : 61) {
        const Case at("bit " + std::to_string(bit));
        Packed broken = packed;
        broken.packets[2][bit / 8] ^= uint8_t(0x80 >> bit % 8);
        Reason reason;
        const auto track = openTrack(makeMp4(broken, sound), reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        CHECK(!track->ending().failed());
        CHECK_SAME(got.size(), whole.size());
        const size_t from = size_t(2 * kFrames - 441) * 2, to = size_t(3 * kFrames + 441) * 2; // with a fade of 10 ms on both sides
        CHECK(std::equal(got.begin(), got.begin() + ptrdiff_t(from), whole.begin()));
        CHECK(std::equal(got.begin() + ptrdiff_t(to), got.end(), whole.begin() + ptrdiff_t(to)));
        if (track->gaps().empty())
            unnoticed += got == whole ? 0 : 1;
        else
            ++told;
    }
    note(std::to_string(told) + " wrong bits are told, " + std::to_string(unnoticed) + " are heard and not told");
    CHECK(told > 0);
}

TEST(alac_and_mp4_cut_and_broken_files_harm_nobody)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    const Bytes front = makeMp4(encode(sound), sound, { .tablesFirst = true }), back = makeMp4(encode(sound), sound);
    proveCuts(front, sound.stored());
    proveCuts(back, sound.stored());
    const Sound small = makeSound(44100, 2, 16, 9000), wide = makeSound(48000, 6, 24, 6000);
    survive(makeMp4(encode(small, 1024), small, { .tablesFirst = true }), 12000);
    survive(makeMp4(encode(wide), wide), 8000);
}
