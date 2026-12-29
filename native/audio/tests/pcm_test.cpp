// WAV and AIFF in every storage they know.
#include "../src/codecs/pcm/pcm.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

namespace {

// The sound's samples as a file of this layout stores them.
Bytes pack(const Sound &sound, const PcmLayout &layout)
{
    Writer out;
    const uint32_t width = layout.bytes * 8u;
    for (const int32_t sample : sound.samples) {
        uint64_t bits = 0;
        if (layout.kind == PcmKind::Float) {
            const double value = std::ldexp(double(sample), 1 - int(sound.bits));
            if (layout.bytes == 8) {
                std::memcpy(&bits, &value, 8);
            } else {
                const auto narrow = float(value);
                uint32_t word = 0;
                std::memcpy(&word, &narrow, 4);
                bits = word;
            }
        } else {
            bits = uint64_t(uint32_t(sample)) << (width - sound.bits);
            if (layout.kind == PcmKind::Unsigned)
                bits ^= 0x80;
        }
        if (layout.bigEndian)
            out.be(bits, layout.bytes);
        else
            out.le(bits, layout.bytes);
    }
    return out.data;
}

Bytes wantedOf(const Sound &sound, const PcmLayout &layout)
{
    return layout.kind == PcmKind::Float ? pack(sound, { PcmKind::Float, layout.bytes, false }) : sound.stored();
}

Format wantedFormat(const Sound &sound, const PcmLayout &layout, uint32_t bits)
{
    Format format = sound.format();
    format.type = layout.type();
    format.bits = bits;
    return format;
}

struct WavOptions {
    bool extensible = false, longForm = false, sizeUnknown = false, otherChunks = false;
    uint32_t layout = 0;
    uint32_t said = 0; // bits, if not those of the storage
};

Bytes wav(const Sound &sound, const PcmLayout &layout, const WavOptions &options = {})
{
    const Bytes samples = pack(sound, layout);
    const uint32_t code = layout.kind == PcmKind::Float ? 3 : 1, width = layout.bytes * 8u;
    const uint32_t frame = layout.bytes * sound.channels;
    Writer body;
    body.text("WAVE");
    if (options.longForm)
        body.text("ds64").le(28, 4).le(0, 8).le(samples.size(), 8).le(uint64_t(sound.frames()), 8).le(0, 4);
    if (options.otherChunks)
        body.text("LIST").le(5, 4).text("INFOx").le(0, 1); // an odd size is followed by one byte more
    body.text("fmt ").le(options.extensible ? 40 : 16, 4).le(options.extensible ? 0xFFFE : code, 2).le(sound.channels, 2);
    body.le(sound.rate, 4).le(uint64_t(sound.rate) * frame, 4).le(frame, 2).le(options.said ? options.said : width, 2);
    if (options.extensible) {
        body.le(22, 2).le(sound.bits, 2).le(options.layout, 4).le(code, 2);
        body.bytes({ 0, 0, 0, 0, 0x10, 0, 0x80, 0, 0, 0xAA, 0, 0x38, 0x9B, 0x71 });
    }
    body.text("data").le(options.longForm || options.sizeUnknown ? 0xFFFFFFFFu : samples.size(), 4).bytes(samples);
    if (options.otherChunks)
        body.text("id3 ").le(4, 4).le(0, 4);
    Writer out;
    out.text(options.longForm ? "RF64" : "RIFF").le(options.longForm ? 0xFFFFFFFFu : body.data.size(), 4).bytes(body.data);
    return out.data;
}

// The 80 bit number AIFF keeps its rate in.
void writeRate(Writer &out, uint32_t rate)
{
    int exponent = 16383 + 31;
    uint64_t digits = uint64_t(rate) << 32;
    while (!(digits >> 63)) {
        digits <<= 1;
        --exponent;
    }
    out.be(uint64_t(exponent), 2).be(digits, 8);
}

Bytes aiff(const Sound &sound, const PcmLayout &layout, const std::string &packing = "", bool commonLast = false)
{
    const Bytes samples = pack(sound, layout);
    Writer common, data, body;
    common.text("COMM").be(packing.empty() ? 18 : 24, 4).be(sound.channels, 2).be(uint64_t(sound.frames()), 4);
    common.be(sound.bits, 2);
    writeRate(common, sound.rate);
    if (!packing.empty())
        common.text(packing).be(0, 2);
    data.text("SSND").be(samples.size() + 8 + 6, 4).be(6, 4).be(0, 4).be(0, 6).bytes(samples); // six bytes of offset
    if (data.data.size() % 2)
        data.be(0, 1);
    body.text(packing.empty() ? "AIFF" : "AIFC").text("NAME").be(3, 4).text("abc").be(0, 1);
    body.bytes(commonLast ? data.data : common.data).bytes(commonLast ? common.data : data.data);
    Writer out;
    out.text("FORM").be(body.data.size(), 4).bytes(body.data);
    return out.data;
}

Bytes id3Of(const std::vector<std::string> &notes)
{
    std::vector<Id3Frame> frames;
    for (const std::string &note : notes)
        frames.push_back(textFrame(note));
    return id3Tag(3, frames);
}

const AddFileKind wavFiles({ "WAV", [](const Sound &sound, const std::vector<std::string> &notes) {
    const Bytes tag = id3Of(notes);
    return Writer().bytes(makeWav(sound)).text("id3 ").le(tag.size(), 4).bytes(tag).data;
} });
const AddFileKind aiffFiles({ "AIFF", [](const Sound &sound, const std::vector<std::string> &notes) {
    const Bytes tag = id3Of(notes);
    return Writer().bytes(aiff(sound, { PcmKind::Signed, 2, true })).text("ID3 ").be(tag.size(), 4).bytes(tag).data;
} });

} // namespace

TEST(wav_every_storage_gives_every_sample_and_every_jump)
{
    struct Row {
        uint32_t bits;
        PcmLayout layout;
        uint32_t counted;
    };
    for (const Row &row : { Row { 8, { PcmKind::Unsigned, 1 }, 8 }, Row { 16, { PcmKind::Signed, 2 }, 16 },
                            Row { 24, { PcmKind::Signed, 3 }, 24 }, Row { 32, { PcmKind::Signed, 4 }, 32 },
                            Row { 24, { PcmKind::Float, 4 }, 32 }, Row { 32, { PcmKind::Float, 8 }, 64 } })
        for (const uint32_t channels : { 1u, 2u, 6u, 8u }) {
            const Case at(std::to_string(row.bits) + " bit, " + std::to_string(row.layout.bytes) + " bytes, "
                          + std::to_string(channels) + " channels");
            const Sound sound = makeSound(44100, channels, row.bits, 30011);
            const Bytes wanted = wantedOf(sound, row.layout);
            proveExact(wav(sound, row.layout), wantedFormat(sound, row.layout, row.counted), wanted);
            proveCuts(wav(sound, row.layout), wanted, 12);
        }
}

TEST(wav_headers_of_every_kind_are_read)
{
    const Sound sound = makeSound(96000, 2, 24, 20000);
    const PcmLayout plain { PcmKind::Signed, 3 };
    const Format format = sound.format();
    proveExact(wav(sound, plain, { .otherChunks = true }), format, sound.stored());
    proveExact(wav(sound, plain, { .longForm = true }), format, sound.stored());
    proveExact(wav(sound, plain, { .sizeUnknown = true }), format, sound.stored());

    const Sound four = makeSound(48000, 4, 20, 9000);
    Format named = four.format();
    named.layout = FrontLeft | FrontRight | SideLeft | SideRight;
    proveExact(wav(four, { PcmKind::Signed, 3 }, { .extensible = true, .layout = named.layout }), named, four.stored());
}

TEST(wav_numbers_in_more_bytes_than_they_need_are_no_noise)
{
    for (const uint32_t channels : { 1u, 2u, 6u }) {
        const Case at(std::to_string(channels) + " channels");
        const Sound sound = makeSound(48000, channels, 24, 9000), small = makeSound(48000, channels, 16, 9000);
        proveExact(wav(sound, { PcmKind::Signed, 4 }, { .said = 24 }), sound.format(), sound.stored());
        Format wide = small.format();
        wide.type = SampleType::S32;
        const Bytes stored = pack(small, { PcmKind::Signed, 4 });
        proveExact(wav(small, { PcmKind::Signed, 3 }, { .said = 16 }), wide, stored);
        proveExact(wav(small, { PcmKind::Signed, 4 }, { .said = 16 }), wide, stored);

        // One of the two is wrong, or there is none: the bits count, as everybody reads them.
        const Bytes plain = wav(sound, { PcmKind::Signed, 3 });
        for (const size_t place : { size_t(28), size_t(32) }) {
            Bytes odd = plain;
            odd[place] = uint8_t(odd[place] + 1);
            proveExact(odd, sound.format(), sound.stored());
        }
        Bytes silent = plain;
        std::fill_n(silent.begin() + 28, 6, uint8_t(0));
        proveExact(silent, sound.format(), sound.stored());

        // The size of a frame says four bytes, the bytes a second say three: the samples decide.
        const auto put = [](Bytes file, size_t place, uint32_t value, int bytes) {
            for (int i = 0; i < bytes; ++i)
                file[place + size_t(i)] = uint8_t(value >> (8 * i));
            return file;
        };
        const Bytes four = wav(sound, { PcmKind::Signed, 4 }, { .said = 24 });
        proveExact(put(four, 28, 48000 * 3 * channels, 4), sound.format(), sound.stored());
        proveExact(put(plain, 32, 4 * channels, 2), sound.format(), sound.stored());
        // Silence does not, and then two against one do.
        Sound nothing = sound;
        std::fill(nothing.samples.begin(), nothing.samples.end(), 0);
        proveExact(wav(nothing, { PcmKind::Signed, 4 }, { .said = 24 }), sound.format(), nothing.stored());
        proveExact(put(wav(nothing, { PcmKind::Signed, 3 }), 32, 4 * channels, 2), sound.format(), nothing.stored());
        // Floats that call themselves whole numbers, behind a silence.
        for (const int64_t quiet : { int64_t(0), int64_t(6000) }) {
            Sound late = makeLoud(48000, channels, 24, 9000);
            std::fill_n(late.samples.begin(), size_t(quiet) * channels, 0);
            Reason reason;
            CHECK(openTrack(put(wav(late, { PcmKind::Float, 4 }, { .said = 24 }), 20, 1, 2), reason) == nullptr);
            CHECK(reason.fault == Fault::Unsupported);
        }

        // Both are, and nothing fits them.
        for (const PcmLayout &layout : { PcmLayout { PcmKind::Signed, 3 }, PcmLayout { PcmKind::Unsigned, 1 }, PcmLayout { PcmKind::Float, 4 } }) {
            Bytes odd = wav(layout.bytes == 1 ? makeSound(48000, channels, 8, 900) : sound, layout);
            odd[28] = uint8_t(odd[28] + 1);
            odd[32] = uint8_t(odd[32] + 1 + 4 * channels);
            Reason reason;
            CHECK(openTrack(odd, reason) == nullptr);
            CHECK(reason.fault == Fault::Unsupported);
        }
    }
}

TEST(wav_rates_and_channels_outside_the_core_are_refused_with_a_reason)
{
    Sound sound = makeSound(48000, 2, 16, 100);
    sound.rate = 768001;
    Reason reason;
    CHECK(openTrack(makeWav(sound), reason) == nullptr);
    CHECK(reason.fault == Fault::Unsupported);
    sound.rate = 768000;
    CHECK(openTrack(makeWav(sound), reason) != nullptr);

    Bytes packed = makeWav(sound);
    packed[20] = 2; // a packed kind of sound inside a WAV file
    CHECK(openTrack(packed, reason) == nullptr);
    CHECK(reason.fault == Fault::Unsupported);
}

TEST(the_telephone_laws_are_the_standards_own)
{
    // Every code once. Known values from G.711's tables, and the order every code must have.
    for (const bool a : { true, false }) {
        const Case at(a ? "A-law" : "mu-law");
        Writer codes;
        for (int code = 0; code < 256; ++code)
            codes.le(uint64_t(code), 1);
        Writer file;
        file.text("RIFF").le(4 + 24 + 8 + 256, 4).text("WAVE").text("fmt ").le(16, 4).le(a ? 6 : 7, 2).le(1, 2);
        file.le(8000, 4).le(8000, 4).le(1, 2).le(8, 2).text("data").le(256, 4).bytes(codes.data);
        Reason reason;
        const auto track = openTrack(file.data, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->format().bits, 16u);
        std::vector<int16_t> values(256);
        CHECK_SAME(track->read(values.data(), 256), size_t(256));
        const auto value = [&values](int code) { return int(values[size_t(code)]); };
        if (a) {
            CHECK_SAME(value(0xD5), 8);
            CHECK_SAME(value(0x55), -8);
            CHECK_SAME(value(0xAA), 32256);
            CHECK_SAME(value(0x2A), -32256);
            CHECK_SAME(value(0x80), 5504);
        } else {
            CHECK_SAME(value(0xFF), 0);
            CHECK_SAME(value(0x80), 32124);
            CHECK_SAME(value(0x00), -32124);
            CHECK_SAME(value(0xF0), 120);
            CHECK_SAME(value(0xEF), 132);
        }
        for (int i = 0; i < 128; ++i) {
            const int mask = a ? 0x55 : 0x7F;
            CHECK_SAME(value((0x80 | i) ^ mask), -value(i ^ mask));
            if (i > 0)
                CHECK(value((0x80 | i) ^ mask) > value((0x80 | (i - 1)) ^ mask));
        }
    }
}

TEST(aiff_every_storage_gives_every_sample_and_every_jump)
{
    struct Row {
        uint32_t bits;
        PcmLayout layout;
        const char *packing;
        uint32_t counted;
    };
    for (const Row &row :
         { Row { 8, { PcmKind::Signed, 1, true }, "", 8 }, Row { 12, { PcmKind::Signed, 2, true }, "", 12 },
           Row { 16, { PcmKind::Signed, 2, true }, "", 16 }, Row { 24, { PcmKind::Signed, 3, true }, "", 24 },
           Row { 32, { PcmKind::Signed, 4, true }, "", 32 }, Row { 16, { PcmKind::Signed, 2, true }, "NONE", 16 },
           Row { 16, { PcmKind::Signed, 2, false }, "sowt", 16 }, Row { 8, { PcmKind::Unsigned, 1, true }, "raw ", 8 },
           Row { 24, { PcmKind::Signed, 3, true }, "in24", 24 }, Row { 24, { PcmKind::Float, 4, true }, "fl32", 32 },
           Row { 32, { PcmKind::Float, 8, true }, "FL64", 64 } })
        for (const uint32_t channels : { 1u, 2u }) {
            const Case at(std::string(row.packing) + " " + std::to_string(row.bits) + " bit, " + std::to_string(channels)
                          + " channels");
            const Sound sound = makeSound(44100, channels, row.bits, 20003);
            const Bytes wanted = wantedOf(sound, row.layout), file = aiff(sound, row.layout, row.packing);
            proveExact(file, wantedFormat(sound, row.layout, row.counted), wanted);
            proveCuts(file, wanted, 12);
        }
    const Sound six = makeSound(192000, 6, 16, 5000);
    Format format = six.format();
    format.layout = 0; // AIFF names no speakers beyond two channels
    proveExact(aiff(six, { PcmKind::Signed, 2, true }, "", true), format, six.stored());
}

TEST(a_file_that_claims_more_sound_than_it_holds_is_as_long_as_what_is_there)
{
    const Sound sound = makeSound(48000, 2, 16, 20000);
    const PcmLayout plain { PcmKind::Signed, 2 };
    for (Bytes file : { makeWav(sound), wav(sound, plain, { .longForm = true }), aiff(sound, { PcmKind::Signed, 2, true }) }) {
        const Bytes whole = unpacked(file);
        file.resize(file.size() - 5000 * 4 + 1); // in the middle of a frame
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->frames(), int64_t(15000)); // so nobody can jump to where nothing is
        track->seek(17000);
        CHECK_SAME(track->position(), int64_t(15000));
        track->seek(0);
        const Bytes got = readOn(*track);
        CHECK_SAME(got.size(), size_t(15000 * 4));
        checkBytes(slice(got, 4, 0, 15000 - 480), slice(whole, 4, 0, 15000 - 480), 4, "what is there");
        CHECK(track->ending().fault == Fault::CutShort);
    }
}

TEST(a_wav_file_whose_length_counts_a_byte_that_belongs_to_no_frame_is_whole)
{
    // An odd number of bytes is followed by one more. Some programs count it, and some of those leave it out all the same.
    const Sound sound = makeLoud(44100, 1, 24, 20001);
    Bytes file = makeWav(sound);
    const size_t length = file.size() - size_t(sound.frames()) * 3 - 4;
    const Bytes counted = Writer().le(uint64_t(sound.frames()) * 3 + 1, 4).data;
    std::copy(counted.begin(), counted.end(), file.begin() + ptrdiff_t(length));
    proveExact(file, sound.format(), sound.stored());
}

TEST(an_aiff_file_that_was_never_finished_plays_to_its_end)
{
    // Three lengths were to be filled in at the end: the file's, the count of frames and the sound's.
    const Sound sound = makeSound(48000, 2, 16, 20000);
    const Bytes whole = aiff(sound, { PcmKind::Signed, 2, true });
    const size_t begins = whole.size() - sound.stored().size(), chunk = begins - 6 - 8, counted = begins - 6 - 16 - 16;
    const auto with = [&](uint32_t file, uint32_t frames, uint32_t bytes) {
        Bytes changed = whole;
        for (const auto &[at, value] : { std::pair { size_t(4), file }, { counted, frames }, { chunk - 4, bytes } })
            for (size_t i = 0; i < 4; ++i)
                changed[at + i] = uint8_t(value >> (24 - 8 * i));
        return changed;
    };
    const auto all = uint32_t(whole.size() - 8);
    const auto frames = uint32_t(sound.frames());
    for (const Bytes &file : { with(0, 0, 0), with(0, 0, 8), with(uint32_t(chunk), 0, 8), with(~0u, ~0u, ~0u), with(all, 0, all - uint32_t(chunk) + 8),
                               with(0, frames, 0) })
        proveExact(file, sound.format(), sound.stored());
    // One that is finished and has no sound in it: what stands behind that is none either.
    Bytes empty = with(uint32_t(chunk + 8 + 408 - 8), 0, 8);
    empty.resize(chunk);
    empty = Writer().bytes(empty).be(0, 8).text("ANNO").be(400, 4).bytes(Bytes(400, 0x55)).data;
    Reason reason;
    const auto track = openTrack(empty, reason);
    CHECK(track != nullptr);
    CHECK_SAME(track->frames(), int64_t(0));
}

TEST(a_wav_file_that_was_never_finished_plays_to_its_end)
{
    // Its length was to be filled in at the end, and so was the whole file's: that one ends where the sound begins.
    const Sound sound = makeSound(48000, 2, 16, 20000);
    const Bytes whole = makeWav(sound);
    const size_t begins = whole.size() - sound.stored().size();
    for (const uint32_t said : { 0u, uint32_t(begins - 8) }) {
        const Case at("the file says " + std::to_string(said));
        Bytes file = whole;
        const Bytes length = Writer().le(said, 4).data;
        std::copy(length.begin(), length.end(), file.begin() + 4);
        std::fill_n(file.begin() + ptrdiff_t(begins - 4), 4, uint8_t(0));
        proveExact(file, sound.format(), sound.stored());
    }
    // One that is finished and has no sound in it: what stands behind that is none either.
    Bytes empty(whole.begin(), whole.begin() + ptrdiff_t(begins));
    for (size_t at = begins - 4; at < begins; ++at)
        empty[at] = 0;
    const Bytes note = Writer().text("LIST").le(400, 4).bytes(Bytes(400, 0x55)).data;
    empty.insert(empty.end(), note.begin(), note.end());
    const Bytes length = Writer().le(empty.size() - 8, 4).data;
    std::copy(length.begin(), length.end(), empty.begin() + 4);
    Reason reason;
    const auto track = openTrack(empty, reason);
    CHECK(track != nullptr);
    CHECK_SAME(track->frames(), int64_t(0));
    CHECK(readOn(*track).empty() && !track->ending().failed());
}

TEST(broken_wav_and_aiff_files_harm_nobody)
{
    const Sound sound = makeSound(44100, 2, 16, 3000);
    survive(makeWav(sound), 6000);
    survive(wav(sound, { PcmKind::Signed, 2 }, { .extensible = true, .otherChunks = true, .layout = 3 }), 6000);
    survive(aiff(sound, { PcmKind::Signed, 2, true }, "NONE"), 6000);
    survive(wav(sound, { PcmKind::Float, 4 }), 6000);
    Reason reason;
    CHECK(openTrack({}, reason) == nullptr);
    CHECK(reason.fault == Fault::NotThisFormat);
}
