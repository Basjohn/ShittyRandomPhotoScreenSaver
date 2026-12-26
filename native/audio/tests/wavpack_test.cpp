// WavPack files from the format's own library.
#include <wavpack/wavpack.h>

#include <bit>
#include <cstdio>

#include "../src/base/bytes.h"
#include "tags.h"
#include "wavpack_blocks.h"

using namespace srpss_audio;
using namespace test;

namespace {

struct WavPackOptions {
    int flags = 0;
    int extra = 0;           // how hard it tries
    int blockFrames = 0;     // 0: its own choice
    float bitrate = 0;       // for lossy files, bits for each sample
    bool lengthKnown = true; // while it is written
    bool notes = false;      // a last block without sound
};

int onBlock(void *id, void *data, int32_t n)
{
    auto *file = static_cast<Bytes *>(id);
    file->insert(file->end(), static_cast<uint8_t *>(data), static_cast<uint8_t *>(data) + n);
    return 1;
}

// `numbers`: right-justified in whole bytes, or the bits of floats.
Bytes encode(const Format &format, std::vector<int32_t> numbers, const WavPackOptions &options = {})
{
    Bytes file;
    WavpackConfig config = {};
    const bool isFloat = format.type == SampleType::F32;
    config.bytes_per_sample = int(format.bits + 7) / 8;
    config.bits_per_sample = int(format.bits);
    config.float_norm_exp = isFloat ? 127 : 0;
    config.num_channels = int(format.channels);
    config.channel_mask = int32_t(format.layout);
    config.sample_rate = int32_t(format.rate);
    config.flags = options.flags;
    config.xmode = options.extra;
    config.block_samples = options.blockFrames;
    config.bitrate = options.bitrate;
    const auto frames = int64_t(numbers.size() / format.channels);
    WavpackContext *out = WavpackOpenFileOutput(onBlock, &file, nullptr);
    CHECK(WavpackSetConfiguration64(out, &config, options.lengthKnown ? frames : -1, nullptr) != 0);
    CHECK(WavpackPackInit(out) != 0);
    CHECK(WavpackPackSamples(out, numbers.data(), uint32_t(frames)) != 0);
    CHECK(WavpackFlushSamples(out) != 0);
    if (options.notes) {
        unsigned char sum[16] = { 1, 2, 3 };
        CHECK(WavpackStoreMD5Sum(out, sum) != 0 && WavpackFlushSamples(out) != 0);
    }
    WavpackCloseFile(out);
    return file;
}

Bytes encode(const Sound &sound, const WavPackOptions &options = {})
{
    std::vector<int32_t> numbers = sound.samples;
    for (int32_t &number : numbers)
        number = int32_t(uint32_t(number) << ((sound.bits + 7) / 8 * 8 - sound.bits));
    return encode(sound.format(), numbers, options);
}

struct Source {
    const Bytes &file;
    size_t at = 0;
};

// The whole file as the library itself plays it, as a file and not in its streaming mode.
std::vector<int32_t> reference(const Bytes &file, uint32_t channels)
{
    static WavpackStreamReader64 reader = {
        [](void *id, void *to, int32_t n) {
            auto *source = static_cast<Source *>(id);
            const size_t got = std::min(size_t(n), source->file.size() - source->at);
            std::memcpy(to, source->file.data() + source->at, got);
            source->at += got;
            return int32_t(got);
        },
        nullptr,
        [](void *id) { return int64_t(static_cast<Source *>(id)->at); },
        [](void *id, int64_t to) { return static_cast<Source *>(id)->at = size_t(to), 0; },
        [](void *id, int64_t step, int from) {
            auto *source = static_cast<Source *>(id);
            source->at = size_t((from == SEEK_SET ? 0 : from == SEEK_CUR ? int64_t(source->at) : int64_t(source->file.size())) + step);
            return 0;
        },
        [](void *id, int byte) { return --static_cast<Source *>(id)->at, byte; },
        [](void *id) { return int64_t(static_cast<Source *>(id)->file.size()); },
        [](void *) { return 1; },
        nullptr,
        nullptr
    };
    Source source { file };
    char problem[81] = {};
    WavpackContext *in = WavpackOpenFileInputEx64(&reader, &source, nullptr, problem, OPEN_NORMALIZE, 0);
    CHECK(in != nullptr);
    std::vector<int32_t> sound(size_t(WavpackGetNumSamples64(in)) * channels);
    CHECK_SAME(size_t(WavpackUnpackSamples(in, sound.data(), uint32_t(sound.size() / channels))), sound.size() / channels);
    CHECK_SAME(WavpackGetNumErrors(in), 0);
    WavpackCloseFile(in);
    return sound;
}

void prove(const Sound &sound, const Bytes &file) { proveExact(file, sound.format(), sound.stored()); }

const AddFileKind wavPackFiles({ "WavPack", [](const Sound &sound, const std::vector<std::string> &notes) {
    return Writer().bytes(encode(sound)).bytes(apeTag(notes)).data;
} });

// Where the packets are. With more than two channels each is made of several blocks.
std::vector<Mark> marksOf(const Bytes &file)
{
    std::vector<Mark> marks;
    int64_t end = 0;
    for (size_t at = 0; at < file.size(); at += 8 + le32(file.data() + at + 4)) {
        CHECK(isTag(file.data() + at, "wvpk"));
        if (le32(file.data() + at + 24) & 0x800) {
            marks.push_back({ at, int64_t(le32(file.data() + at + 16)) });
            end = marks.back().frame + le32(file.data() + at + 20);
        }
    }
    marks.push_back({ file.size(), end });
    return marks;
}

} // namespace

TEST(wavpack_every_depth_and_channel_count_gives_every_sample_and_every_jump)
{
    for (const uint32_t bits : { 8u, 12u, 16u, 20u, 24u, 32u })
        for (const uint32_t channels : { 1u, 2u, 3u, 5u, 6u, 8u, 10u }) {
            const Case at(std::to_string(bits) + " bit, " + std::to_string(channels) + " channels");
            const Sound sound = makeSound(bits == 16 ? 44100 : bits == 24 ? 192000 : 50000, channels, bits, 70000);
            prove(sound, encode(sound));
        }
}

TEST(wavpack_every_way_to_pack)
{
    for (const uint32_t bits : { 16u, 24u, 32u })
        for (const int flags : { CONFIG_FAST_FLAG, CONFIG_HIGH_FLAG, CONFIG_HIGH_FLAG | CONFIG_VERY_HIGH_FLAG, CONFIG_EXTRA_MODE,
                                 CONFIG_OPTIMIZE_32BIT, int(CONFIG_OPTIMIZE_MONO) }) {
            const Case at(std::to_string(bits) + " bit, flags " + std::to_string(flags));
            const Sound sound = makeSound(48000, 2, bits, 60000);
            prove(sound, encode(sound, { .flags = flags, .extra = flags == CONFIG_EXTRA_MODE ? 1 : 0 }));
        }
    for (const int frames : { 200, 4096, 50000 }) {
        const Case at("blocks of " + std::to_string(frames));
        const Sound sound = makeSound(48000, 2, 16, 70001);
        prove(sound, encode(sound, { .blockFrames = frames }));
    }
}

TEST(wavpack_floats_keep_every_bit)
{
    for (const uint32_t channels : { 1u, 2u, 6u }) {
        const Case at(std::to_string(channels) + " channels");
        Random random(channels);
        std::vector<int32_t> bits;
        for (int64_t i = 0; i < 60000 * int64_t(channels); ++i) {
            // Now and then one far beyond full scale, which is still sound.
            const auto value = float(i % 1000 < 20 ? 0.0 : (random.unit() - 0.5) * (i % 7000 < 100 ? 5.0 : i % 7001 == 200 ? 500.0 : 1.7));
            bits.push_back(std::bit_cast<int32_t>(value));
        }
        const Format format { 48000, channels, usualLayout(channels), SampleType::F32, 32, false };
        Bytes wanted(bits.size() * 4);
        std::memcpy(wanted.data(), bits.data(), wanted.size());
        proveExact(encode(format, bits), format, wanted);
    }
}

TEST(wavpack_lossy_files_are_the_library_s_own_sound)
{
    for (const uint32_t bits : { 16u, 24u })
        for (const uint32_t channels : { 1u, 2u, 6u }) {
            const Case at(std::to_string(bits) + " bit, " + std::to_string(channels) + " channels");
            Sound sound = makeSound(48000, channels, bits, 60000);
            const Bytes file = encode(sound, { .flags = CONFIG_HYBRID_FLAG, .bitrate = 4 });
            const std::vector<int32_t> played = reference(file, channels);
            CHECK(played != sound.samples); // something was lost
            sound.samples = played;
            prove(sound, file);
        }
}

TEST(wavpack_a_length_not_known_and_tags_and_notes_behind_the_sound)
{
    const Sound sound = makeSound(44100, 2, 16, 90000);
    prove(sound, encode(sound, { .lengthKnown = false }));
    for (const bool known : { true, false }) {
        const Case at(known ? "length known" : "length not known");
        Writer file;
        file.bytes(encode(sound, { .lengthKnown = known, .notes = true }));
        file.text("APETAGEX").le(2000, 4).le(32 + 40, 4).le(1, 4).le(0xA0000000u, 4).le(0, 8).bytes(Bytes(40, 'w'));
        file.text("APETAGEX").le(2000, 4).le(32 + 40, 4).le(1, 4).le(0x80000000u, 4).le(0, 8);
        file.text("TAG").bytes(Bytes(125, 'w'));
        prove(sound, file.data);
    }
}

TEST(wavpack_a_jump_in_files_put_together_takes_the_same_of_two_blocks_for_one_place_as_playing_on)
{
    // Only the first of them plays, and nothing says that there are two. The second one may fill more bytes.
    const int64_t frames = 60 * 4096;
    const Sound loud = makeLoud(44100, 2, 16, frames), alike = makeLoud(44100, 2, 16, frames, 2), mixed = makeSound(44100, 2, 16, frames);
    for (const auto &[first, second] : { std::pair { &loud, &alike }, std::pair { &loud, &mixed }, std::pair { &mixed, &loud } }) {
        const Case at(first == &mixed ? "the first one is smaller" : second == &mixed ? "the second one is smaller" : "as large");
        Bytes file = encode(*first, { .blockFrames = 4096 });
        const Bytes behind = encode(*second, { .blockFrames = 4096 });
        file.insert(file.end(), behind.begin(), behind.end());
        proveSameFrames(file, first->stored(), 4);
    }
    // Neither says how long it is: once the first one has ended, the second one is heard from where that was.
    const Sound shorter = makeLoud(44100, 2, 16, 20 * 4096, 3);
    Bytes file = encode(shorter, { .blockFrames = 4096, .lengthKnown = false }), wanted = shorter.stored();
    const Bytes behind = encode(loud, { .blockFrames = 4096, .lengthKnown = false }), rest = slice(loud.stored(), 4, shorter.frames(), frames);
    file.insert(file.end(), behind.begin(), behind.end());
    wanted.insert(wanted.end(), rest.begin(), rest.end());
    proveSameFrames(file, wanted, 4);
}

TEST(wavpack_a_damaged_place_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    for (const uint32_t channels : { 2u, 6u })
        for (const bool known : { true, false }) {
            const Case at(std::to_string(channels) + " channels, length " + (known ? "known" : "not known"));
            const Sound sound = makeLoud(44100, channels, 16, 50000);
            const Bytes file = encode(sound, { .blockFrames = 5000, .lengthKnown = known });
            // Without its first bytes nobody knows the file; with a damaged first packet the second one describes the sound.
            proveGaps(file, sound.stored(), marksOf(file), { .first = false, .goneLast = known });
            const std::vector<Mark> marks = marksOf(file);
            for (const size_t to : { marks[0].at + 240, marks[1].at }) { // some of the first block only, or nearly all of it
                const Case much("to byte " + std::to_string(to));
                const Bytes broken = destroyed(file, marks[0].at + 200, to);
                Reason reason;
                const auto track = openTrack(broken, reason);
                if (!track)
                    fail("open", 0, reason.text);
                CHECK_SAME(track->format().channels, channels);
                const Bytes got = readOn(*track);
                CHECK_SAME(got.size(), sound.stored().size());
                checkBridged(*track, got, sound.stored());
                CHECK(track->gaps() == std::vector<Gap>({ { 0, 5000, true } }));
                proveGapsAgain(broken, got, sound.stored(), track->gaps());
            }
        }
    const Sound longer = makeLoud(8000, 1, 16, 8000 * 13);
    const Bytes file = encode(longer, { .blockFrames = 1000 });
    proveLimit(file, longer.stored(), marksOf(file));
    const Bytes open = encode(longer, { .blockFrames = 1000, .lengthKnown = false });
    proveLimit(open, longer.stored(), marksOf(open));
}

TEST(wavpack_cut_and_damaged_files_play_what_is_good_and_say_why_they_end)
{
    for (const uint32_t channels : { 2u, 6u }) {
        const Case at(std::to_string(channels) + " channels");
        const Sound sound = makeSound(44100, channels, 16, 60000);
        for (const bool known : { true, false }) {
            const Bytes file = encode(sound, { .blockFrames = 5000, .lengthKnown = known });
            proveCuts(file, sound.stored());
            proveDamage(file, sound.stored(), 0, 2 * 5000);
        }
    }
    Bytes oneBit = encode(makeSound(44100, 2, 16, 5000));
    oneBit[27] = uint8_t(oneBit[27] | 0x80); // now it says that it holds DSD
    Reason reason;
    CHECK(openTrack(oneBit, reason) == nullptr);
    CHECK(reason.fault == Fault::Unsupported);
}

TEST(wavpack_broken_files_harm_nobody)
{
    const Sound sound = makeSound(44100, 6, 16, 9000);
    Bytes plain = encode(sound); // what is broken below still plays when it is whole
    withoutChecksums(plain);
    prove(sound, plain);
    survive(encode(makeSound(44100, 2, 16, 9000), { .blockFrames = 2000 }), 12000, withoutChecksums);
    survive(encode(makeSound(48000, 6, 24, 5000), { .blockFrames = 2000 }), 8000, withoutChecksums);
    survive(encode(makeSound(48000, 1, 16, 9000), { .flags = CONFIG_HYBRID_FLAG, .blockFrames = 2000, .bitrate = 4 }), 12000, withoutChecksums);
}
