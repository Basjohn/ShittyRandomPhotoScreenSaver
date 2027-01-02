// MP3 files from LAME, unpacked by the core and by mpg123's most exact decoder.
#include <lame.h>
#include <mpg123.h>

#include "../src/containers/frame_header.h"
#include "looked.h"
#include "tags.h"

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

const AddFileKind mp3Files({ "MP3", [](const Sound &sound, const std::vector<std::string> &notes) {
    return Writer().bytes(encode(sound)).bytes(apeTag(notes)).data;
}, false });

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

// The same half second again and again, so that the first 64 KB of it, packed, are like all of it.
Sound tenSeconds()
{
    const Sound one = makeSound(44100, 2, 16, 22050);
    Sound sound = one;
    for (int i = 1; i < 20; ++i)
        sound.samples.insert(sound.samples.end(), one.samples.begin(), one.samples.end());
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
    CHECK(track->gaps().empty());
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
        sum += off * off, furthest = larger(furthest, off);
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

// Where each frame of a file begins. `free`: a free format frame has so many bytes, and one more where it says so.
std::vector<size_t> framesOf(const Bytes &file, size_t at = 0, uint32_t free = 0)
{
    std::vector<size_t> frames;
    MpegFrame frame;
    while (at + kMpegHeadBytes <= file.size() && readMpegFrame(file.data() + at, frame) && frame.bytes + free) {
        frames.push_back(at);
        at += frame.free ? free + frame.padding : frame.bytes;
    }
    CHECK_SAME(at, file.size());
    return frames;
}

// The frames with sound. In a file with notes the first frame has none, and LAME's delay and the decoder's come first.
std::vector<Mark> marksOf(const Bytes &file, bool notes, uint32_t free = 0)
{
    std::vector<Mark> marks;
    int64_t place = notes ? -(576 + 529) : 0;
    const std::vector<size_t> frames = framesOf(file, 0, free);
    for (size_t i = notes ? 1 : 0; i < frames.size(); ++i) {
        MpegFrame frame;
        CHECK(readMpegFrame(file.data() + frames[i], frame));
        marks.push_back({ frames[i], place });
        place += frame.samples;
    }
    marks.push_back({ file.size(), place });
    // A frame's packed sound may begin in the frames before it; in quiet places it leans on many of them.
    for (size_t i = 0; i < marks.size(); ++i) {
        uint64_t there = 0;
        for (size_t n = i + 1; n + 1 < marks.size(); ++n) {
            const uint8_t *const head = file.data() + marks[n].at;
            MpegFrame frame;
            CHECK(readMpegFrame(head, frame));
            if (frame.reachesBack(head) <= there)
                break;
            marks[i].lean += frame.samples;
            there += marks[n + 1].at - marks[n].at - frame.mainAt;
        }
    }
    return marks;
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

TEST(mp3_a_tag_that_is_wrong_about_its_length_takes_no_sound_with_it)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    const Bytes plain = encode(sound), all = whole(plain);
    const Bytes tag = apeTag({ "TITLE=" + std::string(300, 'x') });
    const struct {
        const char *what;
        Bytes tag;
        size_t length; // where a byte of it stands, from the end
        uint8_t wrong; // which makes it more than a thousand bytes longer
    } rows[] = {
        { "APE", tag, 19, 6 },
        { "APE without a head", Bytes(tag.begin() + 32, tag.end()), 19, 6 },
        { "lyrics", Writer().text("LYRICSBEGIN").bytes(Bytes(300, 'x')).text("000311LYRICS200").data, 13, '2' },
    };
    for (const auto &row : rows)
        for (const bool wrong : { false, true }) {
            const Case at(std::string(row.what) + (wrong ? ", wrong" : ", as it should be"));
            Bytes file = Writer().bytes(plain).bytes(row.tag).data;
            if (wrong)
                file[file.size() - row.length] = row.wrong;
            checkBytes(whole(file), all, 8, "the song");
        }
}

TEST(mp3_notes_that_miscount_are_not_believed)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    for (const bool variable : { false, true }) {
        const Bytes file = encode(sound, { .kbps = 128, .variable = variable }), all = whole(file);
        const char *const name = variable ? "Xing" : "Info";
        const auto notes = std::search(file.begin(), file.end(), name, name + 4) - file.begin();
        const uint32_t frames = be32(file.data() + notes + 8);
        for (const uint32_t said : { frames / 8, frames * 50 }) { // eight frames to a packet is what Microsoft's encoder gives
            const Case at(std::string(name) + " says " + std::to_string(said) + " frames, not " + std::to_string(frames));
            Bytes wrong = file;
            for (int i = 0; i < 4; ++i)
                wrong[size_t(notes) + 8 + size_t(i)] = uint8_t(said >> (24 - 8 * i));
            Reason reason;
            const auto track = openTrack(wrong, reason);
            CHECK(track != nullptr);
            CHECK_SAME(track->frames(), int64_t(frames) * 1152 - 1105); // what the encoder put behind the sound is not known either
            const Bytes got = readOn(*track);
            CHECK(!track->ending().failed());
            CHECK_SAME(int64_t(got.size() / 8), track->frames());
            checkBytes(slice(got, 8, 0, sound.frames()), all, 8, "the song");
        }
    }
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
        CHECK_SAME(track->gaps().size(), size_t(junk));
        CHECK(!junk || (track->gaps()[0] == Gap { int64_t(one.size() / 8), 0, false }));
        const int64_t untouched = int64_t(one.size() / 8) - (junk ? 441 : 0); // it fades out before the junk
        checkBytes(slice(got, 8, 0, untouched), slice(one, 8, 0, untouched), 8, "the first file");
        const std::vector<float> after = floats(slice(got, 8, int64_t(one.size() / 8), int64_t(two.size() / 4))), mono = floats(two);
        for (size_t i = 2 * 1152; i < mono.size(); ++i)
            CHECK(after[2 * i] == mono[i] && after[2 * i + 1] == mono[i]); // one channel became two
        if (!junk) {
            proveJumps(file, got, 12);
            continue;
        }
        const auto seam = int64_t(one.size() / 8);
        for (const int64_t place : { seam + 5000, seam - 9000, seam }) {
            const Case jump("jump to " + std::to_string(place));
            track->seek(place);
            checkBytes(readOn(*track, 3, 8000), slice(got, 8, place, 8000), 8, "after a jump");
        }
        CHECK_SAME(track->gaps().size(), size_t(1));
    }
}

TEST(mp3_a_song_that_begins_with_one_channel_is_stereo_from_its_first_frame)
{
    const Bytes a = encode(makeSound(44100, 1, 16, 30000, 5), { .kbps = 96, .notes = false });
    const Bytes b = encode(makeSound(44100, 2, 16, 30000), { .notes = false }), file = Writer().bytes(a).bytes(b).data;
    const std::vector<float> got = floats(whole(file)), one = floats(whole(a)), two = floats(whole(b));
    Reason reason;
    CHECK_SAME(openTrack(file, reason)->format().channels, 2u);
    CHECK_SAME(got.size(), one.size() * 2 + two.size());
    for (size_t i = 0; i < one.size(); ++i)
        CHECK(got[2 * i] == one[i] && got[2 * i + 1] == one[i]); // on both sides, as loud as a file with one channel
    CHECK(std::equal(two.begin() + 4 * 1152, two.end(), got.begin() + ptrdiff_t(one.size() * 2 + 4 * 1152)));
}

TEST(mp3_a_look_at_a_file_that_says_its_length_nowhere_is_near_it_and_what_plays_it_has_it)
{
    const Bytes constant = encode(tenSeconds(), { .notes = false }), changing = encode(tenSeconds(), { .variable = true, .notes = false });
    const auto range = [](const Bytes &file) { // between its shortest and its longest frame
        std::vector<size_t> frames = framesOf(file);
        frames.push_back(file.size());
        size_t shortest = file.size(), longest = 0;
        for (size_t i = 1; i < frames.size(); ++i)
            shortest = std::min(shortest, frames[i] - frames[i - 1]), longest = std::max(longest, frames[i] - frames[i - 1]);
        return longest - shortest;
    };
    CHECK(range(constant) <= 1 && range(changing) > 100);
    proveGuess(constant, 0.005); // two frames of 384
    proveGuess(changing, 0.1);
    const Bytes single = encode(makeSound(44100, 1, 16, 10000, 5), { .kbps = 96, .notes = false });
    CHECK_SAME(proveGuess(Writer().bytes(single).bytes(constant).data, 0.1).format.channels, 2u);

    // What the encoder has noted is believed, and so short a file is counted.
    for (const Bytes &file : { encode(tenSeconds()), encode(makeSound(44100, 2, 16, 30000), { .notes = false }) }) {
        const Probed is = looked(file);
        Reason reason;
        CHECK(!is.guessed);
        CHECK_SAME(is.frames, openTrack(file, reason)->frames());
    }
}

TEST(mp3_a_song_that_begins_softly_is_not_told_as_many_times_as_long)
{
    Sound sound { 44100, 2, 16, std::vector<int32_t>(size_t(17 * 44100 * 2), 0) };
    for (int i = 0; i < 3; ++i) {
        const Sound loud = tenSeconds();
        sound.samples.insert(sound.samples.end(), loud.samples.begin(), loud.samples.end());
    }
    const Bytes bare = encode(sound, { .variable = true, .notes = false });
    const std::vector<size_t> frames = framesOf(bare);
    const double all = double(bare.size()) / double(frames.size()), first = double(frames[600]) / 600.0;
    CHECK(first * 2 < all && frames[600] > 50000); // by its beginning it would be more than twice as long
    proveGuess(bare, 0.1);

    // The encoder's notes know how long a frame is on the average, though the file does not end where they say. No frame is read.
    const Bytes noted = encode(sound, { .variable = true }), longer = Writer().bytes(noted).bytes(Bytes(5000, 'x')).data;
    const auto read = [](const Bytes &file, bool isGuessed) {
        size_t count = 0;
        CountedReader reader(file, count);
        const Probed is = *probe(reader, false, kNoStop);
        Reason reason;
        const int64_t there = openTrack(file, reason)->frames();
        CHECK_SAME(is.guessed, isGuessed);
        CHECK(std::abs(double(is.frames - there)) <= 0.02 * double(there));
        return count;
    };
    CHECK(read(longer, true) <= read(noted, false) + 65536);
}

TEST(mp3_another_tag_changes_nothing_of_a_song_seen_from_outside)
{
    const Bytes little = id3Tag(4, { textFrame("TITLE=Another name") }), much = id3Tag(3, { { "PRIV", Bytes(150001, 'x') }, textFrame("TITLE=And another") });
    const Bytes last = Writer().bytes(apeTag({ "Title=A third" })).text("TAG").bytes(Bytes(125, ' ')).data;
    for (const bool variable : { false, true }) {
        const Case at(variable ? "at a changing rate" : "at a constant rate");
        const Bytes file = encode(tenSeconds(), { .variable = variable, .notes = false });
        const Probed plain = looked(file);
        CHECK(plain.guessed);
        CHECK_SAME(plain.packed, uint64_t(file.size()));
        for (const Bytes &front : { Bytes(), little, much })
            for (const Bytes &end : { Bytes(), last }) {
                const Probed is = looked(Writer().bytes(front).bytes(file).bytes(end).data);
                CHECK(is.guessed);
                CHECK_SAME(is.frames, plain.frames);
                CHECK_SAME(is.packed, plain.packed);
            }
    }
}

TEST(mp3_a_change_of_rate_begins_a_further_part)
{
    const Bytes a = encode(makeSound(44100, 2, 16, 30000), { .notes = false });
    for (const bool tagged : { false, true })
        for (const bool notes : { false, true }) {
            const Case at(std::string(tagged ? "a tag" : "nothing") + " between, " + (notes ? "with" : "without") + " notes");
            const Bytes b = encode(makeSound(48000, 1, 16, 40000, 5), { .kbps = 96, .notes = notes });
            Writer file;
            file.bytes(a);
            if (tagged)
                file.text("ID3").be(0x0300, 2).be(0, 1).be(30, 4).bytes(Bytes(30, 1));
            const size_t place = file.data.size();
            file.bytes(b);
            Reason reason;
            const auto first = openTrack(file.data, reason);
            CHECK(first != nullptr);
            CHECK_SAME(first->next(), uint64_t(place));
            checkBytes(readOn(*first), whole(a), 8, "the first part");
            CHECK(!first->ending().failed() && first->gaps().empty());
            const auto second = openTrack(file.data, reason, first->next());
            CHECK(second != nullptr);
            CHECK(second->next() == 0 && second->format().rate == 48000 && second->format().channels == 1);
            checkBytes(readOn(*second), whole(b), 4, "the second part");
        }
}

TEST(mp3_a_file_that_begins_in_the_middle_of_a_stream_plays)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    const Bytes all = encode(sound, { .kbps = 64, .notes = false });
    const std::vector<size_t> frames = framesOf(all);
    size_t start = 8; // at a frame that leans on the ones before it
    MpegFrame shape;
    while (readMpegFrame(all.data() + frames[start], shape) && shape.reachesBack(all.data() + frames[start]) == 0)
        ++start;
    const Bytes file(all.begin() + ptrdiff_t(frames[start]), all.end());
    Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    const std::vector<float> got = floats(readOn(*track)), straight = floats(whole(all));
    CHECK(!track->ending().failed());
    CHECK(track->gaps().size() == 1 && track->gaps()[0].frame == 0 && track->gaps()[0].exact); // it had to be silent, and says so
    CHECK_SAME(got.size(), (frames.size() - start) * 1152 * 2);
    CHECK(std::all_of(got.begin(), got.begin() + 1152 * 2, [](float value) { return value == 0.0f; }));
    const size_t behind = start * 1152 * 2, settled = 12 * 1152 * 2;
    CHECK(std::equal(got.begin() + settled, got.end(), straight.begin() + ptrdiff_t(behind + settled)));
}

TEST(mp3_a_damaged_frame_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    // Its length is one with which LAME's last frame still has sound in it.
    const Sound loud = makeLoud(44100, 2, 16, 59628), changing = makeSound(44100, 2, 16, 59628);
    const Leeway leeway { 2 * 1152 }; // the filters need two frames to come back
    for (const bool notes : { true, false })
        for (const bool variable : { false, true }) {
            if (variable && !notes)
                continue; // the next test
            const Case at(std::string(variable ? "variable rate" : "constant rate") + (notes ? "" : ", no notes"));
            const Bytes file = encode(variable ? changing : loud, { .kbps = 128, .variable = variable, .notes = notes });
            // Nobody checks what is in a frame. And several behind a lost one may lean on it.
            const Ways ways { .body = false, .gone = false, .first = notes, .last = notes, .other = 14 };
            proveGaps(file, whole(file), marksOf(file, notes), ways, 0, leeway);
        }

    // A header that says something else but still is one.
    const Bytes file = encode(loud, { .kbps = 128 }), all = whole(file);
    const std::vector<Mark> marks = marksOf(file, true);
    for (const int code : { 1, 11 }) { // 32 and 192 kbit/s
        const Case at("code " + std::to_string(code));
        Bytes broken = file;
        broken[marks[20].at + 2] = uint8_t((broken[marks[20].at + 2] & 0x0F) | code << 4);
        Reason reason;
        const auto track = openTrack(broken, reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        checkBridged(*track, got, all, leeway);
        CHECK_SAME(got.size(), all.size());
        CHECK_SAME(track->gaps().size(), size_t(1));
        CHECK(track->gaps()[0].exact && track->gaps()[0].frame == marks[20].frame);
        CHECK_SAME(track->gaps()[0].frames, 1152 + marks[20].lean);
    }

    const Sound longer = makeLoud(32000, 1, 16, 32000 * 13);
    for (const bool notes : { true, false }) {
        const Case at(notes ? "with notes" : "no notes");
        const Bytes packed = encode(longer, { .kbps = 128, .notes = notes });
        proveLimit(packed, whole(packed), marksOf(packed, notes), leeway);
    }
}

TEST(mp3_a_song_whose_frames_were_all_made_louder_plays_as_it_says)
{
    // As programs do it that change a file's own gain: each part of a frame says in 8 bits how loud it is, and 12 more are 8 times
    // as loud. That is far more than music needs, but every frame is right.
    const Bytes file = encode(makeLoud(44100, 2, 16, 59628), { .kbps = 128, .mode = STEREO }), all = whole(file);
    Bytes louder = file;
    const std::vector<Mark> marks = marksOf(file, true); // the last one is the file's end
    for (size_t i = 0; i + 1 < marks.size(); ++i)
        for (const int part : { 0, 1, 2, 3 }) {
            const size_t first = (marks[i].at + 4) * 8 + size_t(9 + 3 + 8 + 59 * part + 12 + 9);
            int said = 0;
            for (size_t bit = first; bit < first + 8; ++bit)
                said = said << 1 | ((louder[bit / 8] >> (7 - bit % 8)) & 1);
            CHECK(said + 12 < 256);
            for (size_t bit = first; bit < first + 8; ++bit) {
                const auto one = uint8_t(0x80 >> bit % 8);
                louder[bit / 8] = uint8_t((louder[bit / 8] & ~one) | ((said + 12) >> (first + 7 - bit) & 1 ? one : 0));
            }
        }
    Reason reason;
    const auto track = openTrack(louder, reason);
    CHECK(track != nullptr);
    const Bytes got = readOn(*track);
    CHECK(track->gaps().empty() && !track->ending().failed());
    CHECK_SAME(got.size(), all.size());
    double highest = 0;
    for (size_t i = 0; i < got.size() / 4; ++i) {
        const double value = valueAt(got, SampleType::F32, i);
        highest = larger(highest, std::abs(value));
        CHECK(std::abs(value / 8 - valueAt(all, SampleType::F32, i)) < 1e-6);
    }
    CHECK(highest > 4 && highest < 16);
}

TEST(mp3_a_wrong_bit_in_what_a_frame_says_of_its_loudness_frightens_nobody)
{
    // A frame of two channels has four parts, and each says in 8 bits how loud it is; four more are twice as loud.
    const Bytes file = encode(makeLoud(44100, 2, 16, 59628), { .kbps = 128, .mode = STEREO }), all = whole(file);
    const std::vector<Mark> marks = marksOf(file, true);
    int tried = 0;
    for (const int part : { 0, 1, 2, 3 })
        for (const int wrong : { 0x40, 0x20, 0xFF }) {
            Bytes broken = file;
            uint8_t *const at = broken.data() + marks[20].at + 4;
            const int first = 9 + 3 + 8 + 59 * part + 12 + 9; // of its bits, behind the header
            const auto bitOf = [at](int bit) { return (at[bit / 8] >> (7 - bit % 8)) & 1; };
            int said = 0;
            for (int bit = 0; bit < 8; ++bit)
                said = said << 1 | bitOf(first + bit);
            // Of the later parts only the beginning lies in this frame.
            if ((said | wrong) - said < (part < 2 ? 32 : 48))
                continue;
            for (int bit = 0; bit < 8; ++bit)
                if (wrong >> (7 - bit) & 1)
                    at[(first + bit) / 8] |= uint8_t(0x80 >> (first + bit) % 8);
            const Case where("part " + std::to_string(part) + ", " + std::to_string(said) + " with " + std::to_string(wrong));
            Reason reason;
            const auto track = openTrack(broken, reason);
            CHECK(track != nullptr);
            const Bytes got = readOn(*track);
            checkBridged(*track, got, all, { 2 * 1152 });
            CHECK_SAME(got.size(), all.size());
            CHECK_SAME(track->gaps().size(), size_t(1));
            CHECK(track->gaps()[0].exact && track->gaps()[0].frame == marks[20].frame);
            CHECK_SAME(track->gaps()[0].frames, 1152 + marks[20].lean);
            ++tried;
        }
    CHECK(tried >= 4);
}

TEST(mp3_one_wrong_bit_beside_a_checksum_silences_that_frame_and_no_other)
{
    const struct {
        const char *what;
        uint32_t rate, channels;
        Mp3Options options;
    } rows[] = {
        { "stereo", 44100, 2, { .kbps = 128, .checksums = true, .mode = STEREO } },
        { "one channel, small frames that lean on many", 44100, 1, { .kbps = 64, .checksums = true } },
        { "free format", 44100, 2, { .kbps = 400, .checksums = true, .free = true } },
        { "half the rate", 22050, 2, { .kbps = 64, .checksums = true, .mode = STEREO } },
        { "half the rate, one channel", 16000, 1, { .kbps = 48, .checksums = true } },
    };
    int leaning = 0; // so often the frame behind the damaged one needs all of its packed sound and some of the one before
    for (const auto &row : rows) {
        const Case at(row.what);
        const bool isHalf = row.rate < 32000;
        const Bytes file = encode(makeLoud(row.rate, row.channels, 16, isHalf ? 15000 : 30000), row.options), all = whole(file);
        const std::vector<Mark> marks = marksOf(file, true, row.options.free ? uint32_t(row.options.kbps * 144000) / row.rate : 0);
        CHECK(marks.size() > 22);
        MpegFrame shape;
        const auto isPassed = [&](size_t i) { // by the next frame, which begins its packed sound before all of this one's
            CHECK(readMpegFrame(file.data() + marks[i + 1].at, shape));
            return shape.reachesBack(file.data() + marks[i + 1].at) > marks[i + 1].at - marks[i].at - shape.mainAt;
        };
        size_t n = 11; // LAME saves room up bit by bit, and none in free format
        while (n + 10 < marks.size() && !isPassed(n))
            ++n;
        leaning += isPassed(n);
        CHECK(readMpegFrame(file.data() + marks[n].at, shape));
        CHECK_SAME(shape.sideAt, 6u);
        const int64_t silent = shape.samples + 576 + 480; // and as far as it reaches into the sound behind it, by its window and the filter
        int tried = 0;
        // The first bytes say which frames these are and how long; a wrong bit there is a lost frame.
        for (uint32_t bit = 23; bit < shape.mainAt * 8; ++bit) {
            const Case where("bit " + std::to_string(bit) + " of frame " + std::to_string(n));
            Bytes broken = file;
            broken[marks[n].at + bit / 8] ^= uint8_t(0x80 >> bit % 8);
            Reason reason;
            const auto track = openTrack(broken, reason);
            CHECK(track != nullptr);
            const Bytes got = readOn(*track);
            CHECK(!track->ending().failed());
            CHECK_SAME(got.size(), all.size());
            CHECK_SAME(track->gaps().size(), size_t(1));
            CHECK(track->gaps()[0] == (Gap { marks[n].frame, silent, true }));
            checkBridged(*track, got, all); // and beside that every sample is the undamaged song's, or softer where it fades
            if (bit % 9 == 0 || bit / 8 == 3)
                proveGapsAgain(broken, got, all, track->gaps());
            ++tried;
        }
        CHECK(tried > 90);
    }
    CHECK(leaning >= 2);
}

TEST(mp3_a_wrong_checksum_says_nothing_of_the_first_and_the_last_frame_nor_among_others)
{
    const Bytes file = encode(makeLoud(44100, 2, 16, 59628), { .kbps = 128, .checksums = true, .mode = STEREO }), all = whole(file);
    const std::vector<Mark> marks = marksOf(file, true);
    const size_t count = marks.size() - 1; // the last mark is the file's end
    // A program that cut the song may have made the first and the last frame. Nobody knows what an encoder that wrote them all wrong was
    // thinking of, but its sound is whole. The same of a part that somebody made softer.
    const struct {
        const char *what;
        size_t from, to;
    } rows[] = { { "the first", 0, 1 }, { "the last", count - 1, count }, { "all of them", 0, count }, { "those of a part", 12, 32 } };
    for (const auto &row : rows) {
        const Case at(row.what);
        Bytes wrong = file;
        for (size_t i = row.from; i < row.to; ++i)
            wrong[marks[i].at + 5] ^= 0x55;
        checkBytes(whole(wrong), all, 8, "the sound");
    }

    // A measurement that was kept before checksums were read (2 was its number) is not true of such a song any more.
    Bytes broken = file;
    broken[marks[20].at + 5] ^= 0x55;
    MemoryReader reader(broken);
    const auto measured = measure(reader, 10, kNoStop);
    CHECK(measured && measured->gaps.size() == 1 && !measured->trouble.failed());
    CHECK_SAME(kMeasuredBy > 2, true);
}

TEST(mp3_a_damaged_frame_just_before_the_end_is_silent_to_the_end)
{
    const struct {
        uint32_t rate;
        bool notes;
    } rows[] = { { 44100, true }, { 44100, false }, { 22050, true }, { 22050, false } }; // 1152 and 576 samples a frame
    for (const auto &row : rows) {
        const Case at(std::to_string(row.rate) + (row.notes ? " with notes" : " without"));
        const Bytes file = encode(makeLoud(row.rate, 2, 16, 59628), { .kbps = 128, .notes = row.notes, .checksums = true, .mode = STEREO }), all = whole(file);
        const std::vector<Mark> marks = marksOf(file, row.notes);
        const Mark &mark = marks[marks.size() - 3]; // the last mark is the file's end
        Bytes broken = file;
        broken[mark.at + 5] ^= 0x55;
        Reason reason;
        const auto track = openTrack(broken, reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        CHECK(!track->ending().failed());
        CHECK_SAME(got.size(), all.size());
        const int64_t frames = int64_t(all.size() / track->format().frameBytes());
        CHECK_SAME(track->gaps().size(), size_t(1));
        CHECK(track->gaps()[0].frame == mark.frame && track->gaps()[0].frame + track->gaps()[0].frames <= frames);
        checkBridged(*track, got, all);
        proveGapsAgain(broken, got, all, track->gaps());
    }
}

TEST(mp3_where_nobody_knows_how_much_is_missing_the_song_closes_up_and_says_so)
{
    const Bytes file = encode(makeSound(44100, 2, 16, 59628), { .variable = true, .notes = false }), all = whole(file);
    const std::vector<Mark> marks = marksOf(file, false);
    Reason reason;
    const auto track = openTrack(destroyed(file, marks[12].at, marks[12].at + 8), reason);
    CHECK(track != nullptr);
    const Bytes got = readOn(*track);
    CHECK(!track->ending().failed());
    checkBridged(*track, got, all);
    CHECK_SAME(got.size(), all.size() - 1152 * 8);
    CHECK(track->gaps().size() == 1 && !track->gaps()[0].exact && track->gaps()[0].frame == marks[12].frame);
    const int64_t back = marks[12].frame + 6 * 1152, rest = int64_t(got.size() / 8) - back;
    checkBytes(slice(got, 8, back, rest), slice(all, 8, back + 1152, rest), 8, "one frame earlier");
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
            const size_t both = std::min(got.size() - std::min<size_t>(got.size(), 441 * 8), all.size()); // it fades out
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
    survive(Writer().bytes(encode(makeSound(44100, 1, 16, 5000), { .kbps = 64 })).bytes(encode(makeSound(48000, 2, 16, 5000), { .kbps = 96 })).data, 12000);
    // Noise is no MP3 file, whatever stands in it by chance.
    Random random(8);
    Bytes noise(300000);
    for (uint8_t &byte : noise)
        byte = uint8_t(random.next());
    Reason reason;
    CHECK(openTrack(noise, reason) == nullptr);
    CHECK(reason.fault == Fault::NotThisFormat);
}
