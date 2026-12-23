// MP3 files from LAME, unpacked by the core and by mpg123's most exact decoder.
#include <lame.h>
#include <mpg123.h>

#include "../src/containers/mp3_header.h"
#include "support.h"

using namespace srpss_audio;
using namespace test;

namespace {

struct Mp3Options {
    int kbps = 192;
    bool variable = false; // LAME's own choice of every frame's size
    bool notes = true;     // the first frame says how long the sound is
    bool checksums = false, free = false;
    MPEG_mode mode = NOT_SET;
};

Bytes encode(const Sound &sound, const Mp3Options &options = {})
{
    const std::unique_ptr<lame_global_flags, int (*)(lame_global_flags *)> lame(lame_init(), lame_close);
    lame_set_in_samplerate(lame.get(), int(sound.rate));
    lame_set_out_samplerate(lame.get(), int(sound.rate));
    lame_set_num_channels(lame.get(), int(sound.channels));
    lame_set_mode(lame.get(), sound.channels == 1 ? MONO : options.mode);
    lame_set_quality(lame.get(), 7);
    lame_set_write_id3tag_automatic(lame.get(), 0);
    lame_set_bWriteVbrTag(lame.get(), options.notes);
    lame_set_error_protection(lame.get(), options.checksums);
    lame_set_free_format(lame.get(), options.free);
    if (options.variable) {
        lame_set_VBR(lame.get(), vbr_default);
        lame_set_VBR_q(lame.get(), 4);
    } else {
        lame_set_brate(lame.get(), options.kbps);
    }
    CHECK(lame_init_params(lame.get()) >= 0);

    const auto frames = size_t(sound.frames());
    std::vector<float> planes[2];
    for (size_t i = 0; i < sound.samples.size(); ++i)
        planes[i % sound.channels].push_back(float(std::ldexp(double(sound.samples[i]), 1 - int(sound.bits))));
    if (sound.channels == 1)
        planes[1] = planes[0];
    Bytes file(frames * 5 + 100000);
    int n = lame_encode_buffer_ieee_float(lame.get(), planes[0].data(), planes[1].data(), int(frames), file.data(),
                                          int(file.size()));
    CHECK(n >= 0);
    const int rest = lame_encode_flush(lame.get(), file.data() + n, int(file.size()) - n);
    CHECK(rest >= 0);
    file.resize(size_t(n + rest));
    if (options.notes) {
        const size_t notes = lame_get_lametag_frame(lame.get(), file.data(), file.size());
        CHECK(notes > 0 && notes < file.size());
    }
    return file;
}

struct Source {
    const Bytes &file;
    size_t at = 0;
};

int onRead(void *self, void *to, size_t n, size_t *got)
{
    auto *source = static_cast<Source *>(self);
    *got = std::min(n, source->file.size() - source->at);
    std::memcpy(to, source->file.data() + source->at, *got);
    source->at += *got;
    return 0;
}

int64_t onSeek(void *self, int64_t to, int from)
{
    auto *source = static_cast<Source *>(self);
    const int64_t base = from == SEEK_SET ? 0 : from == SEEK_CUR ? int64_t(source->at) : int64_t(source->file.size());
    source->at = size_t(std::clamp<int64_t>(base + to, 0, int64_t(source->file.size())));
    return int64_t(source->at);
}

// The whole file through mpg123, encoder delay and padding taken off.
std::vector<float> reference(const Bytes &file, uint32_t rate, uint32_t channels)
{
    int problem = MPG123_OK;
    const std::unique_ptr<mpg123_handle, void (*)(mpg123_handle *)> decoder(mpg123_new("generic", &problem), mpg123_delete);
    CHECK(decoder != nullptr);
    mpg123_param(decoder.get(), MPG123_ADD_FLAGS, MPG123_FORCE_FLOAT | MPG123_GAPLESS | MPG123_QUIET, 0);
    Source source { file };
    CHECK_SAME(mpg123_reader64(decoder.get(), onRead, onSeek, nullptr), int(MPG123_OK));
    CHECK_SAME(mpg123_open_handle64(decoder.get(), &source), int(MPG123_OK));
    long gotRate = 0;
    int gotChannels = 0, encoding = 0;
    CHECK_SAME(mpg123_getformat(decoder.get(), &gotRate, &gotChannels, &encoding), int(MPG123_OK));
    CHECK_SAME(uint32_t(gotRate), rate);
    CHECK_SAME(uint32_t(gotChannels), channels);
    CHECK_SAME(encoding, int(MPG123_ENC_FLOAT_32));
    std::vector<float> sound;
    for (int result = MPG123_OK; result == MPG123_OK;) {
        float piece[4096];
        size_t bytes = 0;
        result = mpg123_read(decoder.get(), piece, sizeof piece, &bytes);
        sound.insert(sound.end(), piece, piece + bytes / sizeof(float));
        CHECK(result == MPG123_OK || result == MPG123_DONE);
    }
    return sound;
}

Bytes whole(const Bytes &file)
{
    Reason reason;
    const auto track = openTrack(file, reason);
    if (!track)
        fail("open", 0, reason.text);
    Bytes sound = readOn(*track);
    CHECK(!track->ending().failed());
    CHECK_SAME(track->gaps(), 0u);
    CHECK_SAME(int64_t(sound.size() / track->format().frameBytes()), track->frames());
    return sound;
}

std::vector<float> floats(const Bytes &bytes)
{
    std::vector<float> out(bytes.size() / sizeof(float));
    std::memcpy(out.data(), bytes.data(), bytes.size());
    return out;
}

// ISO 11172-4's bounds for a decoder of full accuracy, against 16 bit numbers: 2^-15 / sqrt(12) for the mean, 2^-14 for
// the furthest sample.
void checkClose(const std::vector<float> &got, const std::vector<float> &wanted, size_t first = 0)
{
    CHECK_SAME(got.size(), wanted.size());
    double sum = 0, furthest = 0;
    for (size_t i = first; i < got.size(); ++i) {
        const double off = std::abs(double(got[i]) - double(wanted[i]));
        sum += off * off, furthest = std::max(furthest, off);
    }
    const double mean = std::sqrt(sum / double(std::max<size_t>(got.size() - first, 1)));
    const Case at("mean " + std::to_string(mean * 32768) + ", furthest " + std::to_string(furthest * 32768) + " of 16 bit steps");
    CHECK(mean < 1.0 / 32768.0 / std::sqrt(12.0));
    CHECK(furthest < 1.0 / 16384.0);
}

void prove(const Sound &sound, const Bytes &file, bool notes = true)
{
    Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    CHECK(track->format() == (Format { sound.rate, sound.channels, usualLayout(sound.channels), SampleType::F32, 32, false }));
    if (notes)
        CHECK_SAME(track->frames(), sound.frames()); // exactly as many as went into the encoder
    const Bytes got = whole(file);
    checkClose(floats(got), reference(file, sound.rate, sound.channels));
    proveJumps(file, got, 12);
}

// Where each frame of a file begins.
std::vector<size_t> framesOf(const Bytes &file, size_t at = 0)
{
    std::vector<size_t> frames;
    Mp3Frame frame;
    while (at + kMp3HeadBytes <= file.size() && readMp3Frame(file.data() + at, frame) && frame.bytes) {
        frames.push_back(at);
        at += frame.bytes;
    }
    CHECK_SAME(at, file.size());
    return frames;
}

// Everything that may stand around the frames.
Bytes betweenTags(const Bytes &plain)
{
    Writer file;
    file.text("ID3").be(0x0400, 2).be(0, 1).be(0x0204, 4).bytes(Bytes(260, 0xFF)); // seven bits a byte: 256 + 4
    file.bytes(plain);
    file.text("APETAGEX").le(2000, 4).le(32 + 40, 4).le(1, 4).le(0xA0000000u, 4).le(0, 8).bytes(Bytes(40, 0xFF)); // header
    file.text("APETAGEX").le(2000, 4).le(32 + 40, 4).le(1, 4).le(0x80000000u, 4).le(0, 8);
    file.text("LYRICSBEGIN").bytes(Bytes(20, 0xFF)).text("000031LYRICS200");
    file.text("TAG").bytes(Bytes(125, 0xFF));
    return file.data;
}

// A file that counts what is read of it.
class CountedReader final : public Reader {
public:
    CountedReader(Bytes data, size_t &count) : inner_(std::move(data)), count_(count) { }
    uint64_t size() const override { return inner_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        const size_t got = inner_.read(at, to, n);
        count_ += got;
        return got;
    }

private:
    MemoryReader inner_;
    size_t &count_;
};

} // namespace

TEST(mp3_every_rate_matches_mpg123_with_the_length_that_was_packed)
{
    for (const uint32_t rate : { 44100u, 48000u, 32000u, 22050u, 24000u, 16000u, 11025u, 12000u, 8000u })
        for (const uint32_t channels : { 1u, 2u })
            for (const bool variable : { false, true }) {
                const Case at(std::to_string(rate) + " Hz, " + std::to_string(channels) + (variable ? " ch, VBR" : " ch, CBR"));
                const Sound sound = makeSound(rate, channels, 16, 40000 + rate / 7);
                prove(sound, encode(sound, { .kbps = rate >= 32000 ? 192 : rate >= 16000 ? 96 : 48, .variable = variable }));
            }
}

TEST(mp3_every_way_to_pack_a_frame)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    // Long reach back into earlier frames; these are too small for LAME's notes.
    prove(sound, encode(sound, { .kbps = 32, .notes = false }), false);
    prove(sound, encode(sound, { .kbps = 320 }));
    prove(sound, encode(sound, { .kbps = 128, .checksums = true }));
    prove(sound, encode(sound, { .kbps = 128, .mode = STEREO }));
    prove(sound, encode(sound, { .kbps = 128, .mode = JOINT_STEREO }));
    prove(sound, encode(sound, { .kbps = 400, .free = true }));
    prove(sound, encode(sound, { .kbps = 128, .notes = false }), false);
    prove(sound, encode(sound, { .variable = true, .notes = false }), false);
}

TEST(mp3_between_tags_of_every_kind)
{
    const Sound sound = makeSound(44100, 2, 16, 30000);
    const Bytes plain = encode(sound), wanted = whole(plain);
    checkBytes(whole(betweenTags(plain)), wanted, 8, "between tags");
    Writer padded; // zeros in front, as after a tag that was made shorter
    padded.bytes(Bytes(3000, 0)).bytes(plain).bytes(Bytes(777, 0));
    const std::vector<float> got = floats(whole(padded.data)), all = floats(wanted);
    CHECK(got.size() >= all.size());
    CHECK(std::equal(all.begin(), all.end(), got.begin()));
}

TEST(mp3_a_file_with_notes_opens_without_being_read_through)
{
    const Sound sound = makeSound(44100, 2, 16, 900000);
    const Bytes file = betweenTags(encode(sound, { .kbps = 320 }));
    size_t count = 0;
    Reason reason;
    const auto track = Track::open(std::make_unique<CountedReader>(file, count), reason);
    CHECK(track != nullptr);
    CHECK_SAME(track->frames(), sound.frames());
    const Case at(std::to_string(count) + " of " + std::to_string(file.size()) + " bytes");
    CHECK(count < file.size() / 3);
}

TEST(mp3_joined_files_and_junk_between_frames_play_on_and_are_counted)
{
    const Sound first = makeSound(44100, 2, 16, 30000), second = makeSound(44100, 1, 16, 30000, 5);
    const Bytes a = encode(first, { .notes = false }), b = encode(second, { .kbps = 96, .notes = false });
    const size_t frames = framesOf(a).size() + framesOf(b).size();
    Writer joined, broken;
    joined.bytes(a).text("ID3").be(0x0300, 2).be(0, 1).be(30, 4).bytes(Bytes(30, 1)).bytes(b);
    broken.bytes(a).bytes(Bytes(999, 0x55)).bytes(b);
    for (const bool junk : { false, true }) {
        const Case at(junk ? "junk between" : "a tag between");
        const Bytes &file = junk ? broken.data : joined.data;
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->frames(), int64_t(frames * 1152));
        const Bytes got = readOn(*track), one = whole(a), two = whole(b);
        CHECK(!track->ending().failed());
        CHECK_SAME(track->gaps(), junk ? 1u : 0u);
        checkBytes(slice(got, 8, 0, int64_t(one.size() / 8)), one, 8, "the first file");
        const std::vector<float> after = floats(slice(got, 8, int64_t(one.size() / 8), int64_t(two.size() / 4))), mono = floats(two);
        for (size_t i = 2 * 1152; i < mono.size(); ++i)
            CHECK(after[2 * i] == mono[i] && after[2 * i + 1] == mono[i]); // one channel became two
        proveJumps(file, got, 12);
    }
}

TEST(mp3_a_file_that_begins_in_the_middle_of_a_stream_plays)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    const Bytes all = encode(sound, { .kbps = 64, .notes = false });
    const std::vector<size_t> frames = framesOf(all);
    size_t start = 8; // at a frame that leans on the ones before it
    Mp3Frame shape;
    while (readMp3Frame(all.data() + frames[start], shape) && shape.reachesBack(all.data() + frames[start]) == 0)
        ++start;
    const Bytes file(all.begin() + ptrdiff_t(frames[start]), all.end());
    Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    const std::vector<float> got = floats(readOn(*track)), straight = floats(whole(all));
    CHECK(!track->ending().failed());
    CHECK(track->gaps() >= 1); // the first frame had to be silent, and that is said
    CHECK_SAME(got.size(), (frames.size() - start) * 1152 * 2);
    CHECK(std::all_of(got.begin(), got.begin() + 1152 * 2, [](float value) { return value == 0.0f; }));
    const size_t behind = start * 1152 * 2, settled = 12 * 1152 * 2;
    CHECK(std::equal(got.begin() + settled, got.end(), straight.begin() + ptrdiff_t(behind + settled)));
}

TEST(mp3_cut_files_play_what_is_there_and_say_so)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    for (const bool notes : { true, false }) {
        const Bytes file = encode(sound, { .kbps = 128, .notes = notes });
        const Bytes all = whole(file);
        Random random(3);
        for (int i = 0; i < 25; ++i) {
            const auto keep = size_t(i < 4 ? int64_t(file.size()) - 1 - i : 2500 + random.below(int64_t(file.size()) - 2501));
            const Case at("cut to " + std::to_string(keep) + " of " + std::to_string(file.size()) + (notes ? "" : ", no notes"));
            Reason reason;
            const auto track = openTrack(Bytes(file.begin(), file.begin() + ptrdiff_t(keep)), reason);
            CHECK(track != nullptr);
            const Bytes got = readOn(*track);
            const size_t both = std::min(got.size(), all.size());
            checkBytes(slice(got, 1, 0, int64_t(both)), slice(all, 1, 0, int64_t(both)), 8, "what was there");
            // Not less than was there, but for the last frames.
            CHECK(double(got.size()) > double(all.size()) * double(keep) / double(file.size()) - 4 * 1152 * 8);
            CHECK(track->ending().fault == Fault::CutShort);
        }
    }
}

TEST(mp3_broken_files_harm_nobody)
{
    const Sound sound = makeSound(44100, 2, 16, 20000);
    survive(encode(sound, { .kbps = 64 }), 25000);
    survive(encode(sound, { .kbps = 128, .notes = false, .checksums = true }), 25000);
    survive(encode(sound, { .kbps = 400, .free = true }), 25000);
    // Noise is no MP3 file, whatever stands in it by chance.
    Random random(8);
    Bytes noise(300000);
    for (uint8_t &byte : noise)
        byte = uint8_t(random.next());
    Reason reason;
    CHECK(openTrack(noise, reason) == nullptr);
    CHECK(reason.fault == Fault::NotThisFormat);
}
