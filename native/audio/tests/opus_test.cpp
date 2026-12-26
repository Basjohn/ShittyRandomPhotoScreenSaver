// Opus files from libopus's encoder in libogg's pages, against libopus fed with the same packets by hand.
#include <opus_multistream.h>

#include "../src/base/bytes.h"
#include "ogg.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

namespace {

struct OpusOptions {
    int packet = 960;      // frames in each
    int bitrate = 128000;  // of all channels together
    int application = OPUS_APPLICATION_AUDIO;
    int gain = 0;          // in 256ths of a decibel
    int64_t before = 0;    // the count starts here, as in a recording cut out of a stream
    std::vector<std::string> notes = {};
};

struct Packed {
    Bytes file;
    std::vector<float> wanted; // libopus's sound, in our channel order, without delay and padding
    int64_t delay = 0;
};

// Half a second behind a gap, as after a jump, the decoder is back on the sound: less than half a step of 16 bit sound away.
constexpr Leeway kLeeway { 24000, 1.0 / 65536 };

Packed encode(const Sound &sound, const OpusOptions &options = {})
{
    const auto channels = int(sound.channels);
    int streams = 0, coupled = 0, problem = 0;
    uint8_t map[8] = {};
    const std::unique_ptr<OpusMSEncoder, void (*)(OpusMSEncoder *)> encoder(
        opus_multistream_surround_encoder_create(48000, channels, channels > 2 ? 1 : 0, &streams, &coupled, map,
                                                 options.application, &problem),
        opus_multistream_encoder_destroy);
    CHECK_SAME(problem, int(OPUS_OK));
    opus_multistream_encoder_ctl(encoder.get(), OPUS_SET_BITRATE(options.bitrate));
    opus_int32 delay = 0;
    opus_multistream_encoder_ctl(encoder.get(), OPUS_GET_LOOKAHEAD(&delay));

    Writer head;
    head.text("OpusHead").le(1, 1).le(sound.channels, 1).le(uint64_t(delay), 2).le(44100, 4).le(uint64_t(options.gain), 2);
    head.le(channels > 2 ? 1 : 0, 1);
    if (channels > 2)
        head.le(uint64_t(streams), 1).le(uint64_t(coupled), 1).bytes(Bytes(map, map + channels));
    const Bytes tags = Writer().text("OpusTags").bytes(vorbisComments(options.notes)).data;

    const std::unique_ptr<OpusMSDecoder, void (*)(OpusMSDecoder *)> decoder(
        opus_multistream_decoder_create(48000, channels, streams, coupled, map, &problem), opus_multistream_decoder_destroy);
    CHECK_SAME(problem, int(OPUS_OK));

    Packed packed;
    OggWriter ogg(77);
    ogg.packet(head.data);
    append(packed.file, ogg.pages(true));
    ogg.packet(tags);
    append(packed.file, ogg.pages(true));
    std::vector<float> all;
    const int64_t frames = sound.frames();
    for (int64_t at = 0; at < frames + delay; at += options.packet) {
        std::vector<float> in(size_t(options.packet * channels), 0.0f), out(size_t(5760 * channels));
        for (int64_t i = 0; i < options.packet && at + i < frames; ++i)
            for (size_t c = 0; c < sound.channels; ++c)
                in[size_t(i) * sound.channels + theirs(sound.channels, c)]
                    = float(std::ldexp(double(sound.samples[size_t(at + i) * sound.channels + c]), 1 - int(sound.bits)));
        Bytes bytes(20000);
        const int n = opus_multistream_encode_float(encoder.get(), in.data(), options.packet, bytes.data(), int(bytes.size()));
        CHECK(n > 0);
        bytes.resize(size_t(n));
        const bool last = at + options.packet >= frames + delay;
        ogg.packet(bytes, options.before + (last ? frames + delay : at + options.packet), last);
        append(packed.file, ogg.pages(last));
        CHECK_SAME(opus_multistream_decode_float(decoder.get(), bytes.data(), n, out.data(), 5760, 0), options.packet);
        all.insert(all.end(), out.begin(), out.begin() + ptrdiff_t(options.packet * channels));
    }
    for (int64_t i = delay; i < delay + frames; ++i)
        for (size_t c = 0; c < sound.channels; ++c)
            packed.wanted.push_back(all[size_t(i) * sound.channels + theirs(sound.channels, c)]);
    packed.delay = delay;
    return packed;
}

const AddFileKind opusFiles({ "Opus", [](const Sound &sound, const std::vector<std::string> &notes) {
    return encode(sound, { .notes = notes }).file;
}, false });

void prove(const Sound &sound, const Packed &packed)
{
    Reason reason;
    const auto track = openTrack(packed.file, reason);
    if (!track)
        fail("open", 0, reason.text);
    CHECK(track->format() == (Format { 48000, sound.channels, usualLayout(sound.channels), SampleType::F32, 32, false }));
    CHECK_SAME(track->frames(), sound.frames()); // exactly as many as went into the encoder
    checkBytes(readOn(*track), bytesOf(packed.wanted), sound.format().channels * 4, "the whole track");
    CHECK(!track->ending().failed());
}

// Opus carries its past in every packet, so after a jump the decoder comes near the sound a straight reading has, not onto
// it. How near: the error's power against the sound's own, in decibels, the worst of many jumps.
double worstJump(const Packed &packed, uint32_t channels)
{
    Reason reason;
    const auto track = openTrack(packed.file, reason);
    CHECK(track != nullptr);
    const size_t frame = channels * 4;
    const Bytes all = bytesOf(packed.wanted);
    const auto frames = int64_t(all.size() / frame);
    double level = 0;
    for (const float value : packed.wanted)
        level += double(value) * double(value) / double(packed.wanted.size());
    Random random(4);
    double worst = -200;
    for (int i = 0; i < 60; ++i) {
        const int64_t place = i == 0 ? frames - 1 : i == 1 ? 0 : random.below(frames);
        track->seek(place);
        CHECK_SAME(track->position(), place);
        const std::vector<float> got = floatsOf(readOn(*track, uint64_t(i), 4800));
        const std::vector<float> wanted = floatsOf(slice(all, frame, place, 4800));
        CHECK_SAME(got.size(), wanted.size()); // to the very frame, up to the very end
        double off = 0;
        for (size_t k = 0; k < got.size(); ++k)
            off += (double(got[k]) - double(wanted[k])) * (double(got[k]) - double(wanted[k])) / double(got.size());
        worst = std::max(worst, 10 * std::log10(off / level + 1e-20));
        if (place == 0)
            checkBytes(bytesOf(got), slice(all, frame, 0, 4800), frame, "back at the beginning");
    }
    return worst;
}

// All figures are told together when one of them is too high.
struct Jumps {
    std::string told;
    double worst = -200;

    void add(const std::string &what, double decibels)
    {
        told += what + ": " + std::to_string(int(std::floor(decibels))) + " dB; ";
        worst = std::max(worst, decibels);
    }
    void check(double most)
    {
        const Case at(told);
        CHECK(worst < most);
    }
};

} // namespace

TEST(opus_every_packet_length_and_channel_count_is_libopus_s_own_sound)
{
    Jumps jumps;
    for (const uint32_t channels : { 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u })
        for (const int packet : { 120, 240, 480, 960, 1920, 2880 }) {
            if (channels > 2 && packet != 960)
                continue;
            const Case at(std::to_string(channels) + " channels, packets of " + std::to_string(packet));
            const Sound sound = makeSound(48000, channels, 16, 50000);
            const Packed packed = encode(sound, { .packet = packet, .bitrate = int(64000 * channels) });
            prove(sound, packed);
            jumps.add(std::to_string(channels) + "/" + std::to_string(packet), worstJump(packed, channels));
        }
    jumps.check(-80);
}

TEST(opus_speech_at_low_rates_and_music_at_high_ones)
{
    const Sound sound = makeSound(48000, 2, 16, 90000);
    Jumps jumps;
    for (const int bitrate : { 8000, 16000, 24000, 40000, 256000, 510000 }) {
        const Case at(std::to_string(bitrate) + " bits a second");
        const Packed packed = encode(sound, { .bitrate = bitrate, .application = bitrate < 32000 ? OPUS_APPLICATION_VOIP : OPUS_APPLICATION_AUDIO });
        prove(sound, packed);
        jumps.add(std::to_string(bitrate), worstJump(packed, 2));
    }
    jumps.check(-80);
}

TEST(opus_the_gain_of_the_file_is_applied)
{
    const Sound sound = makeSound(48000, 2, 16, 20000);
    const Packed plain = encode(sound), quiet = encode(sound, { .gain = -6 * 256 });
    Reason reason;
    const auto track = openTrack(quiet.file, reason);
    CHECK(track != nullptr);
    const std::vector<float> got = floatsOf(readOn(*track));
    CHECK_SAME(got.size(), plain.wanted.size());
    const double gain = std::pow(10.0, -6.0 / 20.0);
    for (size_t i = 0; i < got.size(); ++i)
        CHECK(std::abs(double(got[i]) - gain * double(plain.wanted[i])) < 1e-4);
}

// The file's own gain does it here, for a wrong bit does not get past the checksum of its page.
TEST(opus_what_would_be_far_too_loud_is_damaged)
{
    for (const int gain : { 30, 40, 60 }) {
        const Case at(std::to_string(gain) + " dB");
        const Packed packed = encode(makeLoud(48000, 2, 16, 96000), { .gain = gain * 256 });
        Reason reason;
        const auto track = openTrack(packed.file, reason);
        CHECK(track != nullptr);
        const std::vector<float> got = floatsOf(readOn(*track));
        CHECK(std::all_of(got.begin(), got.end(), [](float value) { return std::abs(value) <= 16; }));
        CHECK(got.size() < packed.wanted.size() / 4); // no shreds of it either, while the decoder finds its level again
        CHECK(track->gaps().empty());
        CHECK(track->ending().fault == Fault::Damaged);
    }
}

TEST(opus_a_place_that_is_far_too_loud_is_one_gap_and_the_song_goes_on)
{
    constexpr int64_t kSecond = 48000;
    Sound sound = makeLoud(48000, 2, 16, 4 * kSecond);
    for (size_t i = 0; i < sound.samples.size(); ++i)
        if (const auto frame = int64_t(i / 2); frame < kSecond || frame >= 2 * kSecond)
            sound.samples[i] /= 100;
    const Packed packed = encode(sound, { .gain = 40 * 256 });
    Reason reason;
    const auto track = openTrack(packed.file, reason);
    CHECK(track != nullptr);
    const std::vector<float> got = floatsOf(readOn(*track));
    CHECK(!track->ending().failed());
    CHECK_SAME(got.size(), packed.wanted.size());
    CHECK_SAME(track->gaps().size(), size_t(1));
    const Gap gap = track->gaps()[0];
    const Case at("a gap from " + std::to_string(gap.frame) + " on, of " + std::to_string(gap.frames) + " frames");
    CHECK(gap.exact && gap.frame > kSecond - 2000 && gap.frame < kSecond + 2000);
    CHECK(gap.frame + gap.frames > 2 * kSecond && gap.frame + gap.frames < 2 * kSecond + 24000 + 4 * 960);
    for (size_t i = size_t(gap.frame + gap.frames + 480) * 2; i < got.size(); ++i)
        CHECK(std::abs(double(got[i]) - 100 * double(packed.wanted[i])) < 0.01); // that has not the file's gain in it
}

TEST(opus_a_recording_cut_out_of_a_stream_begins_at_its_first_sound)
{
    const Sound sound = makeSound(48000, 2, 16, 40000);
    prove(sound, encode(sound, { .before = 987654321 }));
}

TEST(opus_beside_a_stream_of_another_kind_and_before_another_recording)
{
    const Sound sound = makeSound(48000, 2, 16, 40000);
    const Packed packed = encode(sound);
    const std::vector<size_t> pages = pagesOf(packed.file);
    OggWriter other(5);
    Bytes mixed;
    other.packet(Bytes(64, 'x'));
    append(mixed, other.pages(true));
    for (size_t i = 0; i + 1 < pages.size(); ++i) {
        mixed.insert(mixed.end(), packed.file.begin() + ptrdiff_t(pages[i]), packed.file.begin() + ptrdiff_t(pages[i + 1]));
        if (i == 0)
            continue; // the first pages stand together
        other.packet(Bytes(300, 'y'), int64_t(i));
        append(mixed, other.pages(true));
    }
    prove(sound, { mixed, packed.wanted, packed.delay });

    // Two recordings in one file, a short one and a long one behind: the first ends where it does, and the second is a further
    // part.
    for (const int64_t length : { int64_t(3000), int64_t(500000) }) {
        const Case at("a second recording of " + std::to_string(length));
        Bytes joined = packed.file;
        Packed second = encode(makeSound(48000, 2, 16, length, 9), { .before = 0 });
        for (const size_t page : pagesOf(second.file)) // libogg was told the same serial number both times
            if (page < second.file.size())
                second.file[page + 14] ^= 0xFF;
        mendPages(second.file);
        append(joined, second.file);
        Reason reason;
        const auto track = openTrack(joined, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->frames(), sound.frames());
        checkBytes(readOn(*track), bytesOf(packed.wanted), 8, "the first recording");
        CHECK(!track->ending().failed());
        CHECK_SAME(track->next(), uint64_t(packed.file.size()));
        const auto part = openTrack(joined, reason, track->next()), alone = openTrack(second.file, reason);
        CHECK(part != nullptr && alone != nullptr);
        CHECK(part->frames() == alone->frames() && part->next() == 0);
        checkBytes(readOn(*part), readOn(*alone), 8, "the second recording");
    }
}

TEST(opus_two_recordings_with_the_same_number_are_two_parts)
{
    // Each should have its own, but some programs always take the same one. The last file is so long that nothing of the
    // first recording lies in what is read of its end.
    const Packed first = encode(makeLoud(48000, 2, 16, 40000));
    for (const int64_t length : { int64_t(3000), int64_t(60000), int64_t(1500000) }) {
        const Case at("a second recording of " + std::to_string(length));
        const Packed second = encode(makeLoud(48000, 2, 16, length, 9));
        CHECK(second.file.size() > 200000 || length < 100000);
        Bytes joined = first.file;
        append(joined, second.file);
        Reason reason;
        const auto track = openTrack(joined, reason);
        CHECK(track != nullptr);
        checkBytes(slice(readOn(*track), 8, 0, 40000), bytesOf(first.wanted), 8, "the first recording");
        CHECK(!track->ending().failed());
        CHECK_SAME(track->next(), uint64_t(first.file.size()));
        CHECK(track->frames() >= 40000 && track->frames() < 41000); // what fills up its last packet may be known too late
        for (const int64_t jump : { int64_t(30000), int64_t(9000) }) {
            track->seek(jump);
            const Bytes got = readOn(*track);
            CHECK_SAME(int64_t(got.size() / 8), track->frames() - jump);
        }
        const auto part = openTrack(joined, reason, track->next()), alone = openTrack(second.file, reason);
        CHECK(part != nullptr && alone != nullptr);
        checkBytes(readOn(*part), readOn(*alone), 8, "the second recording");
    }
}

TEST(opus_a_damaged_place_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    const Sound sound = makeLoud(48000, 2, 16, 200000);
    const Packed packed = encode(sound);
    // Whether it began with the page that is missing or was cut out of a stream there, such a file does not say. A packet
    // may go on from one page to the next.
    proveGaps(packed.file, bytesOf(packed.wanted), marksOf(packed.file, packed.delay), { .goneFirst = false }, 960, kLeeway);
    proveGapBeforeTheLast(packed.file, bytesOf(packed.wanted), marksOf(packed.file, packed.delay));
    const Packed longer = encode(makeLoud(48000, 1, 16, 48000 * 13));
    proveLimit(longer.file, bytesOf(longer.wanted), marksOf(longer.file, longer.delay), kLeeway);
    note("furthest from the original, half a second behind a gap: " + std::to_string(furthestBehindGap));
}

TEST(opus_damage_in_the_comments_costs_nothing)
{
    const Sound sound = makeSound(48000, 2, 16, 20000);
    const Packed packed = encode(sound);
    const std::vector<size_t> pages = pagesOf(packed.file);
    prove(sound, { destroyed(packed.file, pages[1], pages[2]), packed.wanted, packed.delay });
}

TEST(opus_cut_and_damaged_files_play_what_is_good_and_say_why_they_end)
{
    const Sound sound = makeSound(48000, 2, 16, 90000);
    const Packed packed = encode(sound);
    proveCuts(packed.file, bytesOf(packed.wanted));
    proveDamage(packed.file, bytesOf(packed.wanted), 0, mostLost(marksOf(packed.file)), kLeeway);
}

TEST(opus_broken_files_harm_nobody)
{
    survive(encode(makeSound(48000, 2, 16, 9000)).file, 12000, mendPages);
    survive(encode(makeSound(48000, 6, 16, 6000), { .bitrate = 300000 }).file, 8000, mendPages);
}
