// FLAC against its own encoder: every depth, channel count and frame size, and streams the encoder does not write.
#include <FLAC/metadata.h>
#include <FLAC/stream_encoder.h>

#include "../src/containers/flac_header.h"
#include "mend.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

namespace {

struct FlacOptions {
    uint32_t level = 5, blockSize = 0;
    int64_t seekEvery = 0;       // frames between seek points, 0: no table
    bool lengthUnknown = false;  // as a program writes that streams into a pipe
    uint32_t layout = 0;         // named in a comment
};

struct Sink {
    Bytes data;
    size_t at = 0;
    bool fixed = false; // cannot go back
};

FLAC__StreamEncoderWriteStatus onWrite(const FLAC__StreamEncoder *, const FLAC__byte bytes[], size_t n, uint32_t, uint32_t,
                                       void *self)
{
    auto *sink = static_cast<Sink *>(self);
    if (sink->at + n > sink->data.size())
        sink->data.resize(sink->at + n);
    std::memcpy(sink->data.data() + sink->at, bytes, n);
    sink->at += n;
    return FLAC__STREAM_ENCODER_WRITE_STATUS_OK;
}

FLAC__StreamEncoderSeekStatus onSeek(const FLAC__StreamEncoder *, FLAC__uint64 at, void *self)
{
    auto *sink = static_cast<Sink *>(self);
    if (sink->fixed)
        return FLAC__STREAM_ENCODER_SEEK_STATUS_UNSUPPORTED;
    sink->at = size_t(at);
    return FLAC__STREAM_ENCODER_SEEK_STATUS_OK;
}

FLAC__StreamEncoderTellStatus onTell(const FLAC__StreamEncoder *, FLAC__uint64 *at, void *self)
{
    auto *sink = static_cast<Sink *>(self);
    if (sink->fixed)
        return FLAC__STREAM_ENCODER_TELL_STATUS_UNSUPPORTED;
    *at = sink->at;
    return FLAC__STREAM_ENCODER_TELL_STATUS_OK;
}

Bytes encode(const Sound &sound, const FlacOptions &options = {})
{
    const std::unique_ptr<FLAC__StreamEncoder, void (*)(FLAC__StreamEncoder *)> encoder(FLAC__stream_encoder_new(),
                                                                                        FLAC__stream_encoder_delete);
    FLAC__stream_encoder_set_streamable_subset(encoder.get(), false);
    FLAC__stream_encoder_set_channels(encoder.get(), sound.channels);
    FLAC__stream_encoder_set_bits_per_sample(encoder.get(), sound.bits);
    FLAC__stream_encoder_set_sample_rate(encoder.get(), sound.rate);
    FLAC__stream_encoder_set_compression_level(encoder.get(), options.level);
    if (options.blockSize)
        FLAC__stream_encoder_set_blocksize(encoder.get(), options.blockSize);
    if (!options.lengthUnknown)
        FLAC__stream_encoder_set_total_samples_estimate(encoder.get(), FLAC__uint64(sound.frames()));

    std::vector<FLAC__StreamMetadata *> blocks;
    if (options.seekEvery) {
        blocks.push_back(FLAC__metadata_object_new(FLAC__METADATA_TYPE_SEEKTABLE));
        FLAC__metadata_object_seektable_template_append_spaced_points_by_samples(blocks.back(), uint32_t(options.seekEvery),
                                                                                 FLAC__uint64(sound.frames()));
        FLAC__metadata_object_seektable_template_append_placeholders(blocks.back(), 3);
        FLAC__metadata_object_seektable_template_sort(blocks.back(), true);
    }
    if (options.layout) {
        blocks.push_back(FLAC__metadata_object_new(FLAC__METADATA_TYPE_VORBIS_COMMENT));
        const std::string mask = "0x" + std::to_string(options.layout); // digits below ten only, so both readings agree
        const std::pair<std::string, std::string> comments[]
            = { { "TITLE", "a title" }, { "WAVEFORMATEXTENSIBLE_CHANNEL_MASK", mask } };
        for (const auto &[name, value] : comments) {
            FLAC__StreamMetadata_VorbisComment_Entry entry;
            CHECK(FLAC__metadata_object_vorbiscomment_entry_from_name_value_pair(&entry, name.c_str(), value.c_str()));
            CHECK(FLAC__metadata_object_vorbiscomment_append_comment(blocks.back(), entry, false));
        }
    }
    if (!blocks.empty())
        CHECK(FLAC__stream_encoder_set_metadata(encoder.get(), blocks.data(), uint32_t(blocks.size())));

    Sink sink;
    sink.fixed = options.lengthUnknown;
    CHECK(FLAC__stream_encoder_init_stream(encoder.get(), onWrite, onSeek, onTell, nullptr, &sink)
          == FLAC__STREAM_ENCODER_INIT_STATUS_OK);
    CHECK(FLAC__stream_encoder_process_interleaved(encoder.get(), sound.samples.data(), uint32_t(sound.frames())));
    CHECK(FLAC__stream_encoder_finish(encoder.get()));
    for (FLAC__StreamMetadata *block : blocks)
        FLAC__metadata_object_delete(block);
    return sink.data;
}

// Where the metadata block of this kind begins; without one, where the frames begin.
size_t blockAt(const Bytes &file, int kind)
{
    size_t at = 4;
    for (bool last = false; !last;) {
        if ((file[at] & 0x7F) == kind)
            return at + 4;
        last = (file[at] & 0x80) != 0;
        at += 4 + be24(file.data() + at + 1);
    }
    return at;
}

size_t firstFrame(const Bytes &file) { return blockAt(file, 0x7F); }

struct Piece {
    FlacFrame head;
    Bytes data;
};

// A file's frames, found by the real container.
std::vector<Piece> framesOf(const Bytes &file)
{
    MemoryReader reader(file);
    Contents contents;
    const auto container = makeFlacFile(reader, 0, 0);
    CHECK(!container->open(contents).failed());
    std::vector<Piece> pieces;
    Packet packet;
    Reason reason;
    while (container->next(packet, reason) == Step::Packet) {
        Piece piece { {}, packet.data };
        CHECK(readFlacFrame(piece.data.data(), piece.data.size(), readFlacInfo(contents.setup.data()), piece.head));
        pieces.push_back(piece);
    }
    CHECK(!reason.failed());
    return pieces;
}

// The same frame with its place written another way, checksums made anew.
Bytes renumbered(const Piece &piece, uint64_t number, bool variable)
{
    Writer number8;
    if (number < 0x80) {
        number8.le(number, 1);
    } else {
        int more = 1;
        while (more < 6 && number >> (6 * more + 6 - more))
            ++more;
        number8.le(((0xFF80u >> more) & 0xFF) | (number >> (6 * more)), 1);
        for (int i = more - 1; i >= 0; --i)
            number8.le(0x80 | ((number >> (6 * i)) & 0x3F), 1);
    }
    size_t rest = 5; // behind the old number
    while ((piece.data[rest] & 0xC0) == 0x80 && (piece.data[4] & 0x80))
        ++rest;
    Writer out;
    out.le(0xFF, 1).le(variable ? 0xF9 : 0xF8, 1).le(piece.data[2], 1).le(piece.data[3], 1).bytes(number8.data);
    out.bytes(Bytes(piece.data.begin() + ptrdiff_t(rest), piece.data.begin() + ptrdiff_t(piece.head.bytes) - 1));
    out.le(crc8(0, out.data.data(), out.data.size()), 1);
    out.bytes(Bytes(piece.data.begin() + ptrdiff_t(piece.head.bytes), piece.data.end() - 2));
    out.be(crc16(0, out.data.data(), out.data.size()), 2);
    return out.data;
}

std::vector<Mark> frameMarks(const Bytes &file)
{
    std::vector<Mark> marks { { firstFrame(file), 0 } };
    for (const Piece &piece : framesOf(file))
        marks.push_back({ marks.back().at + piece.data.size(), marks.back().frame + piece.head.samples });
    CHECK_SAME(marks.back().at, file.size());
    return marks;
}

// The same frames in Ogg, each on a page of its own, or behind the first two so many together.
Bytes inOgg(const Bytes &plain, size_t together = 1)
{
    Writer head;
    head.le(0x7F, 1).text("FLAC").le(1, 1).le(0, 1).be(1, 2).text("fLaC").be(0x00000022, 4);
    head.bytes(Bytes(plain.begin() + 8, plain.begin() + 8 + ptrdiff_t(kFlacInfoBytes)));
    OggWriter ogg(3);
    ogg.packet(head.data);
    Bytes file = ogg.pages(true);
    ogg.packet({ 0x84, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0 }); // empty comments, the last block
    append(file, ogg.pages(true));
    const std::vector<Piece> pieces = framesOf(plain);
    int64_t place = 0;
    for (size_t i = 0; i < pieces.size(); ++i) {
        place += pieces[i].head.samples;
        ogg.packet(pieces[i].data, place, i + 1 == pieces.size());
        if (i < 2 || (i - 1) % together == 0)
            append(file, ogg.pages(true));
    }
    append(file, ogg.pages(true));
    return file;
}

// Jumps to all over the song give what playing on gives there, before it was played and afterwards, and leave its length alone.
void proveSameFrames(const Bytes &file, const Bytes &wanted, size_t frameBytes)
{
    const auto frames = int64_t(wanted.size() / frameBytes);
    for (const bool isPlayed : { false, true }) {
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->frames(), frames);
        if (isPlayed)
            checkBytes(readOn(*track), wanted, frameBytes, "from the beginning");
        for (int64_t i = 0; i < 40; ++i) {
            const int64_t jump = frames * (i * 27 % 40) / 40 + 100;
            const Case at((isPlayed ? "played, to frame " : "to frame ") + std::to_string(jump));
            track->seek(jump);
            checkBytes(readOn(*track, 7, 5000), slice(wanted, frameBytes, jump, 5000), frameBytes, "after a jump");
        }
        CHECK_SAME(track->frames(), frames);
    }
}

const AddFileKind flacFiles({ "FLAC", [](const Sound &sound, const std::vector<std::string> &notes) {
    Bytes file = encode(sound);
    Notes others;
    Writer blocks;
    for (const std::string &note : notes)
        if (const auto [name, picture] = halves(note); name == kCover)
            blocks.be(6, 1).be(pictureBlock(picture).size(), 3).bytes(pictureBlock(picture));
        else
            others.push_back(note);
    const Bytes text = vorbisComments(others);
    blocks.be(4, 1).be(text.size(), 3).bytes(text);
    file.insert(file.begin() + 42, blocks.data.begin(), blocks.data.end()); // behind the first one, which every file has
    return file;
} });

} // namespace

Bytes test::makeFlac(const Sound &sound, std::vector<Mark> &marks)
{
    const Bytes file = encode(sound);
    marks = frameMarks(file);
    return file;
}

Bytes test::makeChangingFlac(const std::vector<Sound> &sounds)
{
    Bytes file = encode(sounds.front(), { .blockSize = 4096, .lengthUnknown = true });
    file.resize(firstFrame(file));
    uint64_t number = 0;
    for (const Sound &sound : sounds)
        for (const Piece &piece : framesOf(encode(sound, { .blockSize = 4096 }))) {
            const Bytes frame = renumbered(piece, number++, false);
            file.insert(file.end(), frame.begin(), frame.end());
        }
    return file;
}

TEST(flac_every_depth_and_channel_count_gives_every_sample_and_every_jump)
{
    for (const uint32_t bits : { 8u, 12u, 16u, 20u, 24u, 32u })
        for (const uint32_t channels : { 1u, 2u, 3u, 6u, 8u }) {
            const Case at(std::to_string(bits) + " bit, " + std::to_string(channels) + " channels");
            const Sound sound = makeSound(bits == 24 ? 96000 : 44100, channels, bits, 50000);
            proveExact(encode(sound), sound.format(), sound.stored());
        }
}

TEST(flac_every_frame_size_and_level)
{
    const Sound sound = makeSound(48000, 2, 16, 70000);
    for (const uint32_t size : { 16u, 192u, 576u, 1000u, 1152u, 4096u, 4608u, 65535u })
        for (const uint32_t level : { 0u, 8u }) {
            const Case at("frames of " + std::to_string(size) + ", level " + std::to_string(level));
            proveExact(encode(sound, { .level = level, .blockSize = size }), sound.format(), sound.stored());
        }
}

TEST(flac_seek_tables_help_and_wrong_ones_do_not_mislead)
{
    const Sound sound = makeSound(44100, 2, 16, 400000);
    Bytes file = encode(sound, { .seekEvery = 20000 });
    proveExact(file, sound.format(), sound.stored());
    // The table's offsets moved by a little and by a lot.
    const size_t table = blockAt(file, 3);
    CHECK(table < firstFrame(file));
    std::vector<int64_t> moved;
    for (const size_t point : { size_t(3), size_t(7), size_t(11), size_t(5), size_t(9) }) {
        uint8_t *const entry = file.data() + table + point * 18;
        const uint64_t offset = be64(entry + 8) + (point % 4 == 3 ? 3000 : uint64_t(1) << 62);
        for (int i = 0; i < 8; ++i)
            entry[8 + i] = uint8_t(offset >> (56 - 8 * i));
        moved.push_back(int64_t(be64(entry)));
    }
    proveJumps(file, sound.stored());
    // Right behind such a point its frame is the wanted one, and must not be missed.
    Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    for (const int64_t frame : moved) {
        const Case at("jump behind the point of " + std::to_string(frame));
        track->seek(frame + 5);
        checkBytes(readOn(*track, 1, 9000), slice(sound.stored(), sound.format().frameBytes(), frame + 5, 9000),
                   sound.format().frameBytes(), "after a jump");
    }
    CHECK(track->gaps().empty());
}

TEST(flac_without_a_length_is_played_to_its_end_and_its_last_frame_says_it)
{
    const Sound sound = makeSound(44100, 2, 24, 60000);
    proveExact(encode(sound, { .lengthUnknown = true }), sound.format(), sound.stored());
}

TEST(flac_without_a_length_between_foreign_tags)
{
    const Sound sound = makeSound(44100, 2, 16, 30000);
    for (const bool unknown : { false, true }) {
        Writer file;
        file.text("ID3").be(0x0300, 2).be(0, 1).be(0x0104, 4).bytes(Bytes(132, 0xFF)); // seven bits a byte: 128 + 4
        file.bytes(encode(sound, { .lengthUnknown = unknown }));
        file.text("TAG").bytes(Bytes(125, 0xFF));
        proveExact(file.data, sound.format(), sound.stored());
    }
}

namespace {

// What the description says about the whole sound: 20 bits of rate, 3 of channels, 5 of width, 36 of length.
Bytes described(Bytes file, uint64_t rate, uint64_t channels, uint64_t bits, uint64_t frames)
{
    const Bytes said = Writer().be((rate << 44) | ((channels - 1) << 41) | ((bits - 1) << 36) | frames, 8).data;
    std::copy(said.begin(), said.end(), file.begin() + 18);
    return file;
}

} // namespace

TEST(flac_the_last_frame_knows_the_length_and_not_the_description)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    const Bytes file = encode(sound);
    for (const uint64_t said : { uint64_t(1), uint64_t(20000), uint64_t(59999), uint64_t(60001), uint64_t(5000000), (uint64_t(1) << 36) - 1 }) {
        const Case at("the description says " + std::to_string(said) + " frames");
        proveExact(described(file, 44100, 2, 16, said), sound.format(), sound.stored());
    }
    // Cut off right behind a whole frame, too, everything there is plays and nothing is damaged.
    const std::vector<Mark> marks = frameMarks(file);
    const Mark &end = marks[marks.size() - 2];
    proveExact(Bytes(file.begin(), file.begin() + ptrdiff_t(end.at)), sound.format(), slice(sound.stored(), 4, 0, end.frame));
}

TEST(flac_a_frame_may_be_larger_than_the_description_says)
{
    // Noise, which cannot be packed: every frame is as large as it can be.
    Sound sound { 44100, 2, 16, {} };
    Random random(3);
    for (int i = 0; i < 2 * 50000; ++i)
        sound.samples.push_back(int16_t(random.next()));
    const Bytes file = encode(sound, { .blockSize = 16384 });
    for (const uint32_t said : { 0u, 1u, 16u, 4096u }) {
        const Case at("the description says " + std::to_string(said));
        Bytes wrong = file;
        wrong[8] = wrong[10] = uint8_t(said >> 8), wrong[9] = wrong[11] = uint8_t(said);
        proveExact(wrong, sound.format(), sound.stored());
    }
}

TEST(flac_the_frames_know_what_the_sound_is_and_not_the_description)
{
    const Sound sound = makeSound(24000, 1, 16, 30000);
    const Bytes file = encode(sound);
    proveExact(described(file, 24000, 1, 24, 30000), sound.format(), sound.stored());
    proveExact(described(file, 24000, 5, 16, 30000), sound.format(), sound.stored());
    proveExact(described(file, 96000, 1, 16, 30000), sound.format(), sound.stored());
}

TEST(flac_the_description_is_looked_for_among_all_blocks)
{
    const Sound sound = makeSound(44100, 2, 16, 30000);
    const Bytes file = encode(sound), sounds(file.begin() + ptrdiff_t(firstFrame(file)), file.end());
    const Bytes description(file.begin() + 8, file.begin() + 42), picture(5000, 0xFF);
    const auto build = [&](int place, uint32_t wrong) {
        Writer out;
        out.text("fLaC");
        for (int i = 0; i < 3; ++i) {
            if (i == place)
                out.be(i == 2 ? 0x80 : 0, 1).be(kFlacInfoBytes, 3).bytes(description);
            else
                out.be((i == 2 ? 0x80 : 0) | 6, 1).be(picture.size() + wrong, 3).bytes(picture);
        }
        return out.bytes(sounds).data;
    };
    for (const int place : { 0, 1, 2 }) {
        const Case at("the description is block " + std::to_string(place));
        proveExact(build(place, 0), sound.format(), sound.stored());
    }
    // Behind it, a block that is wrong about its length costs nothing.
    for (const uint32_t wrong : { 1u, 100u, 7000u, 10000000u }) {
        const Case at("wrong by " + std::to_string(wrong));
        proveExact(build(0, wrong), sound.format(), sound.stored());
    }
    Reason reason;
    CHECK(openTrack(build(3, 0), reason) == nullptr);
    CHECK(reason.fault == Fault::Damaged && reason.text == "The description of the sound is missing.");
}

TEST(flac_cut_out_of_a_stream_begins_where_it_was_cut)
{
    const Sound sound = makeSound(44100, 2, 16, 40 * 4096 + 1000);
    const std::vector<Piece> pieces = framesOf(encode(sound, { .blockSize = 4096 }));
    for (const size_t junk : { size_t(0), size_t(895) }) {
        const Case at(std::to_string(junk) + " bytes before the first whole frame");
        Bytes file = destroyed(Bytes(junk), 0, junk);
        for (size_t i = 3; i < pieces.size(); ++i) {
            const Bytes frame = renumbered(pieces[i], 10000 + i, false);
            file.insert(file.end(), frame.begin(), frame.end());
        }
        proveExact(file, sound.format(), slice(sound.stored(), 4, 3 * 4096, sound.frames()));
    }
}

TEST(flac_files_put_together_are_parts_of_one_song)
{
    const Sound first = makeSound(44100, 2, 16, 30000), alike = makeSound(44100, 2, 16, 30000, 2);
    const Sound longer = makeSound(44100, 2, 16, 50000, 3), other = makeSound(48000, 1, 24, 20000, 4);
    for (const std::vector<Sound> &sounds : { std::vector { first, alike }, std::vector { first, longer, alike }, std::vector { longer, first },
                                              std::vector { first, other, first } }) {
        Bytes file;
        std::vector<uint64_t> places;
        for (const Sound &sound : sounds) {
            const Bytes one = encode(sound);
            places.push_back(file.size());
            file.insert(file.end(), one.begin(), one.end());
        }
        places.push_back(0);
        for (size_t i = 0; i < sounds.size(); ++i) {
            const Case at(std::to_string(sounds.size()) + " files, the " + std::to_string(i) + ". of " + std::to_string(sounds[i].frames()) + " frames");
            Reason reason;
            const auto track = openTrack(file, reason, places[i]);
            CHECK(track != nullptr);
            CHECK(track->format() == sounds[i].format());
            CHECK_SAME(track->frames(), sounds[i].frames());
            checkBytes(readOn(*track), sounds[i].stored(), track->format().frameBytes(), "the file");
            CHECK(!track->ending().failed() && track->gaps().empty());
            CHECK_SAME(track->next(), places[i + 1]);
        }
    }
}

TEST(flac_a_change_of_width_plays_in_the_widest)
{
    const std::vector<uint32_t> widths { 16, 8, 24 };
    std::vector<Sound> sounds;
    Sound whole { 44100, 2, 24, {} };
    for (const uint32_t bits : widths) {
        sounds.push_back(makeSound(44100, 2, bits, bits == 24 ? 30000 : 6 * 4096, bits));
        for (const int32_t sample : sounds.back().samples)
            whole.samples.push_back(int32_t(uint32_t(sample) << (24 - bits)));
    }
    proveExact(makeChangingFlac(sounds), whole.format(), whole.stored());
}

TEST(flac_a_change_of_rate_or_channels_begins_a_further_part)
{
    const std::vector<std::vector<Sound>> rows {
        { makeSound(32000, 2, 16, 8 * 4096), makeSound(24000, 2, 16, 5 * 4096, 2), makeSound(48000, 2, 24, 30000, 3) },
        { makeSound(44100, 1, 16, 8 * 4096), makeSound(44100, 6, 16, 5 * 4096, 2), makeSound(44100, 2, 16, 30000, 3) },
        // The end looks like the beginning, so nothing seems odd until the second part is reached.
        { makeSound(44100, 2, 16, 8 * 4096), makeSound(48000, 2, 16, 5 * 4096, 2), makeSound(44100, 2, 16, 30000, 3) },
        { makeSound(44100, 2, 16, 8 * 4096), makeSound(44100, 2, 24, 5 * 4096, 2), makeSound(44100, 2, 16, 30000, 3) },
    };
    for (size_t row = 0; row < rows.size(); ++row) {
        const Bytes file = makeChangingFlac(rows[row]);
        uint64_t place = 0;
        for (size_t i = 0; i < rows[row].size(); ++i) {
            const Case at("row " + std::to_string(row) + ", part " + std::to_string(i));
            const Sound &sound = rows[row][i];
            Reason reason;
            const auto track = openTrack(file, reason, place);
            CHECK(track != nullptr);
            const int64_t atFirst = track->frames();
            const Bytes got = readOn(*track), wanted = sound.stored();
            const size_t frame = track->format().frameBytes();
            CHECK_SAME(track->format().rate, sound.rate);
            CHECK_SAME(track->format().channels, sound.channels);
            CHECK(!track->ending().failed() && track->gaps().empty());
            if (row == 3 && i == 1) { // what follows is only narrower, so it is no part of its own
                CHECK_SAME(track->next(), uint64_t(0));
                CHECK_SAME(int64_t(got.size() / frame), sound.frames() + rows[row][2].frames());
                checkBytes(slice(got, frame, 0, sound.frames()), wanted, frame, "the wide part");
                break;
            }
            CHECK(row >= 2 || atFirst == sound.frames());
            CHECK_SAME(track->frames(), sound.frames());
            checkBytes(got, wanted, frame, "the part");
            for (const int64_t jump : { int64_t(5000), int64_t(0), sound.frames() - 10, int64_t(4096) }) {
                track->seek(jump);
                checkBytes(readOn(*track, 5, 6000), slice(wanted, frame, jump, 6000), frame, "after a jump");
            }
            CHECK((track->next() > place) == (i + 1 < rows[row].size()));
            place = track->next();
        }
    }
}

TEST(flac_speakers_named_in_a_comment)
{
    const Sound sound = makeSound(48000, 2, 16, 5000);
    Format format = sound.format();
    format.layout = 0x30; // the two at the back
    proveExact(encode(sound, { .layout = 30 }), format, sound.stored());
}

TEST(flac_frames_of_changing_size_count_samples)
{
    // The first half in frames of 1152, the second in frames of 4096, joined into one stream that numbers its samples.
    const Sound sound = makeSound(44100, 2, 16, 80 * 1152 + 30000);
    Sound first = sound, second = sound;
    first.samples.resize(80 * 1152 * 2);
    second.samples.erase(second.samples.begin(), second.samples.begin() + 80 * 1152 * 2);
    Bytes file = encode(second, { .blockSize = 4096 });
    const std::vector<Piece> last = framesOf(file);
    file.resize(firstFrame(file));
    file[8] = 1152 >> 8, file[9] = 1152 & 0xFF; // the smallest frame, the largest stays 4096
    const auto frames = uint64_t(sound.frames());
    for (int i = 0; i < 4; ++i)
        file[size_t(22 + i)] = uint8_t(frames >> (24 - 8 * i));
    uint64_t place = 0;
    for (const auto &pieces : { framesOf(encode(first, { .blockSize = 1152 })), last })
        for (const Piece &piece : pieces) {
            const Bytes frame = renumbered(piece, place, true);
            file.insert(file.end(), frame.begin(), frame.end());
            place += piece.head.samples;
        }
    CHECK_SAME(place, frames);
    proveExact(file, sound.format(), sound.stored());
}

TEST(flac_a_frame_header_inside_the_sound_is_not_believed)
{
    // Loud noise is stored as it is, so the bytes of a perfect next header can stand in the middle of a frame.
    Sound sound { 44100, 1, 16, {} };
    Random random(5);
    for (int i = 0; i < 4096 * 6; ++i)
        sound.samples.push_back(int16_t(random.next()));
    const std::vector<Piece> pieces = framesOf(encode(sound, { .blockSize = 4096 }));
    for (size_t k = 0; k + 1 < pieces.size(); ++k)
        for (const size_t place : { size_t(100), size_t(3000) }) {
            const Bytes &next = pieces[k + 1].data;
            for (size_t i = 0; i < 8; ++i)
                sound.samples[k * 4096 + place + i] = int16_t(be16(next.data() + 2 * i));
        }
    const Bytes file = encode(sound, { .blockSize = 4096 });
    size_t planted = 0; // the headers do stand there
    for (size_t k = 0; k + 1 < pieces.size(); ++k) {
        const Bytes &next = pieces[k + 1].data;
        for (auto at = file.begin(); (at = std::search(at, file.end(), next.begin(), next.begin() + 6)) != file.end(); ++at)
            ++planted;
    }
    CHECK(planted >= 3 * (pieces.size() - 1));
    proveExact(file, sound.format(), sound.stored());
}

TEST(flac_a_jump_stays_in_front_of_another_kind_of_sound)
{
    // Behind a long silence, which takes hardly any bytes, the other one's count passes for this one's going on.
    Sound late = makeLoud(44100, 2, 16, 240000);
    std::fill_n(late.samples.begin(), 2 * 180000, 0);
    for (const auto &[first, other] : { std::pair { makeLoud(44100, 2, 16, 30000), makeLoud(48000, 1, 16, 40000) }, std::pair { late, makeLoud(48000, 1, 16, 150000) } }) {
        const Bytes one = encode(first), two = encode(other);
        Bytes file = one;
        append(file, two), append(file, one); // as long as the first, so nothing seems odd until the second one is reached
        for (const int64_t part : { 20, 29, 9 }) {
            const int64_t jump = first.frames() * part / 30;
            const Case at("to frame " + std::to_string(jump) + " of " + std::to_string(first.frames()));
            Reason reason;
            const auto track = openTrack(file, reason);
            CHECK(track != nullptr);
            track->seek(jump);
            CHECK_SAME(track->position(), jump);
            checkBytes(readOn(*track), slice(first.stored(), 4, jump, first.frames()), 4, "the first file");
            CHECK_SAME(track->next(), uint64_t(one.size()));
        }
    }
}

TEST(flac_streams_put_together_without_descriptions_are_parts_too)
{
    // The first one was cut out of a longer stream, so it counts higher than the one behind it ever does. Of the shorter one
    // only the last frame is left, and by that one's length the whole second stream lies less than one of its frames before it.
    const Sound second = makeLoud(44100, 2, 16, 3 * 4096, 2);
    for (const auto &[first, begins] : { std::pair { makeLoud(44100, 2, 16, 5 * 4096 + 700), 10000 }, std::pair { makeLoud(44100, 2, 16, 700), 5 } }) {
        Bytes file;
        size_t border = 0;
        for (const auto &[sound, number] : { std::pair { &first, begins }, std::pair { &second, 0 } }) {
            border = file.size();
            const std::vector<Piece> pieces = framesOf(encode(*sound, { .blockSize = 4096 }));
            for (size_t i = 0; i < pieces.size(); ++i)
                append(file, renumbered(pieces[i], uint64_t(number) + i, false));
        }
        for (const auto &[sound, place, behind] : { std::tuple { &first, size_t(0), border }, std::tuple { &second, border, size_t(0) } }) {
            const Case at("behind " + std::to_string(first.frames()) + " frames, the one at byte " + std::to_string(place));
            Reason reason;
            const auto track = openTrack(file, reason, place);
            CHECK(track != nullptr);
            CHECK_SAME(track->frames(), sound->frames());
            checkBytes(readOn(*track), sound->stored(), 4, "the stream");
            CHECK(!track->ending().failed() && track->gaps().empty());
            CHECK_SAME(track->next(), uint64_t(behind));
            const int64_t jump = std::min<int64_t>(3000, sound->frames() / 2);
            track->seek(jump);
            checkBytes(readOn(*track), slice(sound->stored(), 4, jump, sound->frames()), 4, "after a jump");
        }
    }
}

TEST(flac_where_two_frames_count_to_one_place_a_jump_takes_the_same_one_as_playing_on)
{
    // A piece of another sound put in, with the numbers it had there. What counts back is passed over.
    const Sound song = makeLoud(44100, 2, 16, 24 * 4096), other = makeLoud(44100, 2, 16, 24 * 4096, 2);
    const std::vector<Piece> own = framesOf(encode(song, { .blockSize = 4096 })), foreign = framesOf(encode(other, { .blockSize = 4096 }));
    for (const size_t behind : { size_t(12), size_t(20) }) {
        const Case at("a piece behind frame " + std::to_string(behind));
        Bytes file = encode(song, { .blockSize = 4096, .lengthUnknown = true });
        file.resize(firstFrame(file));
        for (size_t i = 0; i < own.size(); ++i) {
            append(file, own[i].data);
            for (size_t k = 3; i == behind && k < 11; ++k)
                append(file, foreign[k].data);
        }
        proveSameFrames(file, song.stored(), 4);
    }
    // Two streams that do not say how long they are, and nothing else shows that they are two: once the first one has ended,
    // the second one is heard from where that was.
    const Sound shorter = makeLoud(44100, 2, 16, 10 * 4096, 3);
    Bytes file = encode(shorter, { .blockSize = 4096, .lengthUnknown = true });
    append(file, encode(song, { .blockSize = 4096, .lengthUnknown = true }));
    Bytes wanted = shorter.stored();
    append(wanted, slice(song.stored(), 4, shorter.frames(), song.frames()));
    proveSameFrames(file, wanted, 4);
}

TEST(flac_a_jump_into_the_first_of_two_files_does_not_land_in_the_second)
{
    // Of the same length, so that nothing shows on opening that there are two. The second one may fill more bytes.
    const int64_t frames = 60 * 4096;
    const Sound loud = makeLoud(44100, 2, 16, frames), alike = makeLoud(44100, 2, 16, frames, 2), mixed = makeSound(44100, 2, 16, frames);
    for (const auto &[first, second] : { std::pair { &loud, &alike }, std::pair { &loud, &mixed }, std::pair { &mixed, &loud } }) {
        const Case at(first == &mixed ? "the first one is smaller" : second == &mixed ? "the second one is smaller" : "as large");
        Bytes file = encode(*first, { .blockSize = 4096 });
        append(file, encode(*second, { .blockSize = 4096 }));
        proveSameFrames(file, first->stored(), 4);
    }
}

TEST(flac_a_jump_does_not_change_how_long_the_song_is)
{
    // The second stream's last frame begins where the first one's does and ends earlier, and neither says how long it is.
    const Sound first = makeLoud(44100, 2, 16, 3 * 4096), second = makeLoud(44100, 2, 16, 2 * 4096 + 808, 2);
    const Sound longer = makeLoud(44100, 2, 16, 6 * 4096, 2); // the way to a jump to its end stops where it begins
    for (const Sound *behind : { &second, &longer }) {
        Bytes file = encode(first, { .blockSize = 4096, .lengthUnknown = true });
        append(file, encode(*behind, { .blockSize = 4096, .lengthUnknown = true }));
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        const Bytes straight = readOn(*track);
        const int64_t frames = track->frames();
        const uint64_t next = track->next();
        for (const bool isPlayed : { true, false }) {
            const auto other = openTrack(file, reason);
            Track &same = isPlayed ? *track : *other;
            for (const int64_t jump : { int64_t(5000), frames - 700, frames, int64_t(100) }) {
                const Case at((isPlayed ? "played, before " : "before ") + std::to_string(behind->frames()) + " frames, to frame " + std::to_string(jump));
                same.seek(jump);
                checkBytes(readOn(same), slice(straight, 4, jump, frames), 4, "after a jump");
                CHECK_SAME(same.frames(), frames);
                CHECK_SAME(same.next(), next);
            }
        }
    }
}

TEST(flac_a_jump_finds_no_other_end_than_the_way_there_did)
{
    // A single frame of another kind, and behind it a stream that counts from anywhere. Nothing proves that the frame is
    // whole, so it is damage. Once the stream behind it is known, its bytes end where that one begins.
    const Sound first = makeLoud(44100, 2, 16, 8 * 4096), single = makeLoud(48000, 1, 16, 4096), other = makeLoud(32000, 1, 16, 3 * 4096);
    const Bytes front = makeChangingFlac({ first, single }), whole = makeChangingFlac({ first, single, first });
    Bytes file = front;
    const std::vector<Piece> pieces = framesOf(encode(other, { .blockSize = 4096 }));
    for (size_t i = 0; i < pieces.size(); ++i)
        append(file, renumbered(pieces[i], 500 + i, false));
    file.insert(file.end(), whole.begin() + ptrdiff_t(front.size()), whole.end());
    Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    const Bytes straight = readOn(*track);
    checkBytes(slice(straight, 4, 0, first.frames() - 441), slice(first.stored(), 4, 0, first.frames() - 441), 4, "the first sound");
    const int64_t frames = track->frames();
    const uint64_t next = track->next();
    CHECK_SAME(next, uint64_t(front.size()));
    CHECK(track->ending().fault == Fault::Damaged);
    for (const int64_t jump : { int64_t(9000), int64_t(0) }) {
        track->seek(jump);
        checkBytes(readOn(*track), slice(straight, 4, jump, first.frames()), 4, "after a jump");
        CHECK(track->ending().fault == Fault::Damaged);
        CHECK_SAME(track->frames(), frames);
        CHECK_SAME(track->next(), next);
    }
}

TEST(flac_damage_in_front_of_another_kind_of_sound_costs_nothing_else)
{
    const Sound first = makeLoud(44100, 2, 16, 8 * 4096), other = makeLoud(48000, 1, 16, 40000);
    const Bytes one = encode(first), two = encode(other);
    // Files behind each other: the second one counts from its own beginning.
    Bytes files = one;
    append(files, two), append(files, one);
    files[one.size() - 100] ^= 0xFF;
    // A stream that goes on counting, with something else in it where the kind changes.
    Bytes stream = makeChangingFlac({ first, other, first });
    const auto place = std::search(stream.begin(), stream.end(), two.begin() + ptrdiff_t(firstFrame(two)) + 6, two.begin() + ptrdiff_t(firstFrame(two)) + 100);
    CHECK(place != stream.end());
    stream.insert(place - 6, 1000, 0x55);

    for (const Bytes *file : { &files, &stream }) {
        const Case at(file == &files ? "files" : "a stream");
        const int64_t good = file == &files ? 7 * 4096 : 8 * 4096;
        Reason reason;
        const auto track = openTrack(*file, reason);
        CHECK(track != nullptr);
        const Bytes straight = readOn(*track), wanted = first.stored();
        CHECK_SAME(int64_t(straight.size() / 4), good);
        checkBytes(slice(straight, 4, 0, good - 441), slice(wanted, 4, 0, good - 441), 4, "what is good"); // the rest fades out
        CHECK(track->ending().fault == Fault::Damaged);
        CHECK_SAME(track->frames(), first.frames());
        for (const int64_t jump : { int64_t(5000), int64_t(0), good - 1000 }) {
            track->seek(jump);
            CHECK_SAME(track->position(), jump);
            checkBytes(readOn(*track), slice(straight, 4, jump, good), 4, "after a jump");
            CHECK(track->ending().fault == Fault::Damaged);
        }
    }
}

TEST(flac_a_damaged_place_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    for (const uint32_t bits : { 16u, 24u }) {
        const Case at(std::to_string(bits) + " bit");
        const Sound sound = makeLoud(44100, 2, bits, 50000);
        for (const bool unknown : { false, true }) {
            const Bytes file = encode(sound, { .lengthUnknown = unknown });
            proveGaps(file, sound.stored(), frameMarks(file), { .goneLast = false }); // what ends with a whole frame is whole
        }
    }
    const Sound longer = makeLoud(8000, 1, 16, 8000 * 13);
    const Bytes file = encode(longer, { .blockSize = 1152 });
    proveLimit(file, longer.stored(), frameMarks(file));
}

TEST(flac_cut_and_damaged_files_play_what_is_good_and_say_why_they_end)
{
    for (const uint32_t bits : { 16u, 24u }) {
        const Sound sound = makeSound(44100, 2, bits, 60000);
        const Bytes file = encode(sound);
        proveCuts(file, sound.stored());
        proveDamage(file, sound.stored(), firstFrame(file), 2 * 4096);
        const Bytes open = encode(sound, { .lengthUnknown = true });
        proveDamage(open, sound.stored(), firstFrame(open), 2 * 4096, {}, 20);
        // The very last frame cannot be found any more, and the file does not say how long it should be.
        const size_t last = framesOf(open).back().data.size();
        Bytes broken = open;
        broken[open.size() - last] ^= 0xFF;
        Reason reason;
        const auto track = openTrack(broken, reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        CHECK(got.size() < sound.stored().size() && track->ending().failed());
    }
}

TEST(flac_inside_ogg)
{
    for (const uint32_t bits : { 16u, 24u }) {
        const Case at(std::to_string(bits) + " bit");
        const Sound sound = makeSound(bits == 16 ? 44100 : 192000, bits == 16 ? 2 : 6, bits, 70000);
        const Bytes file = inOgg(encode(sound));
        proveExact(file, sound.format(), sound.stored());
        proveCuts(file, sound.stored(), 20);
        const std::vector<Mark> marks = marksOf(file);
        proveDamage(file, sound.stored(), 0, mostLost(marks), {}, 30);
        proveGaps(file, sound.stored(), marks, { .goneFirst = false });
    }
}

TEST(flac_inside_ogg_a_jump_goes_by_the_sound_that_was_heard_and_not_by_what_a_page_says_of_it)
{
    const Sound sound = makeLoud(44100, 2, 16, 24 * 4096);
    Bytes file = inOgg(encode(sound, { .blockSize = 4096 }));
    const std::vector<size_t> pages = pagesOf(file);
    for (const auto &[page, by] : { std::pair { size_t(9), 5 }, std::pair { size_t(15), -9 }, std::pair { size_t(20), 4096 } }) {
        const int64_t granule = granuleOf(file, pages[page]) + by;
        for (int i = 0; i < 8; ++i)
            file[pages[page] + 6 + size_t(i)] = uint8_t(uint64_t(granule) >> (8 * i));
    }
    mendPages(file);
    Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    checkBytes(readOn(*track), sound.stored(), 4, "from the beginning");
    for (int64_t jump = 50; jump < sound.frames(); jump += 2048) {
        const Case at("to frame " + std::to_string(jump));
        track->seek(jump);
        checkBytes(readOn(*track, 7, 5000), slice(sound.stored(), 4, jump, 5000), 4, "after a jump");
    }
    CHECK(track->gaps().empty());

    // The second page is damaged, and what the one behind it says of its place is found by looking at more than was heard so far.
    const Bytes good = inOgg(encode(sound, { .blockSize = 1024 }), 4);
    const std::vector<size_t> places = pagesOf(good);
    const auto broken = openTrack(destroyed(good, places[3] + 100, places[3] + 108), reason);
    CHECK(broken != nullptr);
    const Bytes straight = readOn(*broken);
    CHECK_SAME(straight.size(), sound.stored().size());
    CHECK_SAME(broken->gaps().size(), size_t(1));
    for (const int64_t jump : { int64_t(7000), int64_t(12000), int64_t(50000) }) {
        const Case at("behind damage, to frame " + std::to_string(jump));
        broken->seek(jump);
        checkBytes(readOn(*broken, 7, 5000), slice(sound.stored(), 4, jump, 5000), 4, "after a jump");
    }
}

TEST(flac_broken_files_harm_nobody)
{
    const Sound sound = makeSound(44100, 2, 16, 12000);
    survive(encode(sound, { .blockSize = 1152, .seekEvery = 2000 }), 14000, mendFlac);
    survive(encode(makeSound(48000, 3, 24, 9000)), 10000, mendFlac);
    survive(inOgg(encode(makeSound(44100, 2, 16, 5000), { .blockSize = 1152 })), 7000, mendFlacInPages);
    survive(makeChangingFlac({ makeSound(44100, 2, 16, 3000), makeSound(48000, 1, 16, 3000, 2) }), 7000, mendFlac);
}
