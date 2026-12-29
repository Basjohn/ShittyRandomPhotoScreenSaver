// Vorbis files from libvorbis's encoder, against vorbisfile, the format's own player library.
#include <vorbis/vorbisenc.h>
#define OV_EXCLUDE_STATIC_CALLBACKS
#include <vorbis/vorbisfile.h>

#include "../src/base/bytes.h"
#include "ogg.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

#ifdef SRPSS_AUDIO_CHECKER
// libvorbis's encoder loses one description of itself when it is set up for six channels (vorbisenc.c writes a second one
// over it). It is only in the tests, so the memory checker is told to let this one function pass.
extern "C" __attribute__((visibility("default"))) const char *__lsan_default_suppressions()
{
    return "leak:vorbis_encode_setup_init\n";
}
#endif

namespace {

struct VorbisOptions {
    float quality = 0.4f;
    int64_t moved = 0; // added to every page's count: below 0, the beginning is to be dropped
    std::vector<std::string> notes = {};
    size_t title = 70000; // letters of a title of its own: longer than a page. 0: it has none
};

Bytes encode(const Sound &sound, const VorbisOptions &options = {})
{
    vorbis_info info;
    vorbis_comment comment;
    vorbis_dsp_state dsp;
    vorbis_block block;
    vorbis_info_init(&info);
    CHECK_SAME(vorbis_encode_init_vbr(&info, long(sound.channels), long(sound.rate), options.quality), 0);
    vorbis_comment_init(&comment);
    if (options.title > 0)
        vorbis_comment_add_tag(&comment, "TITLE", std::string(options.title, 't').c_str());
    for (const std::string &note : options.notes)
        vorbis_comment_add(&comment, vorbisComment(note).c_str());
    CHECK_SAME(vorbis_analysis_init(&dsp, &info), 0);
    vorbis_block_init(&dsp, &block);

    OggWriter ogg(1234);
    Bytes file;
    ogg_packet heads[3];
    vorbis_analysis_headerout(&dsp, &comment, &heads[0], &heads[1], &heads[2]);
    ogg.packet(heads[0].packet, size_t(heads[0].bytes));
    append(file, ogg.pages(true));
    ogg.packet(heads[1].packet, size_t(heads[1].bytes));
    ogg.packet(heads[2].packet, size_t(heads[2].bytes));
    append(file, ogg.pages(true));

    const int64_t frames = sound.frames();
    for (int64_t at = 0; at <= frames; at += 1024) {
        const int64_t n = std::min<int64_t>(frames - at, 1024);
        if (n > 0) {
            float **planes = vorbis_analysis_buffer(&dsp, 1024);
            for (int64_t i = 0; i < n; ++i)
                for (size_t c = 0; c < sound.channels; ++c)
                    planes[theirs(sound.channels, c)][i]
                        = float(std::ldexp(double(sound.samples[size_t(at + i) * sound.channels + c]), 1 - int(sound.bits)));
        }
        vorbis_analysis_wrote(&dsp, int(std::max<int64_t>(n, 0))); // 0: that was all
        if (n > 0 && n < 1024)
            vorbis_analysis_wrote(&dsp, 0);
        while (vorbis_analysis_blockout(&dsp, &block) == 1) {
            vorbis_analysis(&block, nullptr);
            vorbis_bitrate_addblock(&block);
            ogg_packet packet;
            while (vorbis_bitrate_flushpacket(&dsp, &packet)) {
                ogg.packet(packet.packet, size_t(packet.bytes), packet.granulepos + options.moved, packet.e_o_s != 0);
                append(file, ogg.pages(packet.e_o_s != 0));
            }
        }
        if (n < 1024)
            break;
    }
    vorbis_block_clear(&block);
    vorbis_dsp_clear(&dsp);
    vorbis_comment_clear(&comment);
    vorbis_info_clear(&info);
    return file;
}

const AddFileKind vorbisFiles({ "Vorbis", [](const Sound &sound, const std::vector<std::string> &notes) {
    return encode(sound, { .notes = notes, .title = 0 });
}, false });

struct Source {
    const Bytes &file;
    size_t at = 0;
};

size_t onRead(void *to, size_t size, size_t count, void *self)
{
    auto *source = static_cast<Source *>(self);
    const size_t n = std::min(size * count, source->file.size() - source->at) / size;
    std::memcpy(to, source->file.data() + source->at, n * size);
    source->at += n * size;
    return n;
}
int onSeek(void *self, ogg_int64_t to, int from)
{
    auto *source = static_cast<Source *>(self);
    const int64_t base = from == SEEK_SET ? 0 : from == SEEK_CUR ? int64_t(source->at) : int64_t(source->file.size());
    if (base + to < 0 || base + to > int64_t(source->file.size()))
        return -1;
    source->at = size_t(base + to);
    return 0;
}
long onTell(void *self) { return long(static_cast<Source *>(self)->at); }

// The whole file as vorbisfile plays it, in our channel order.
Bytes reference(const Bytes &file, uint32_t channels)
{
    Source source { file };
    OggVorbis_File player;
    CHECK_SAME(ov_open_callbacks(&source, &player, nullptr, 0, { onRead, onSeek, nullptr, onTell }), 0);
    std::vector<float> sound;
    for (;;) {
        float **planes = nullptr;
        int section = 0;
        const long frames = ov_read_float(&player, &planes, 4096, &section);
        CHECK(frames >= 0);
        if (frames == 0)
            break;
        for (long i = 0; i < frames; ++i)
            for (size_t c = 0; c < channels; ++c)
                sound.push_back(planes[theirs(channels, c)][i]);
    }
    CHECK_SAME(int64_t(ov_pcm_total(&player, -1)), int64_t(sound.size() / channels));
    ov_clear(&player);
    return bytesOf(sound);
}

void prove(const Bytes &file, uint32_t rate, uint32_t channels)
{
    proveExact(file, { rate, channels, usualLayout(channels), SampleType::F32, 32, false }, reference(file, channels));
}

} // namespace

TEST(vorbis_every_rate_channel_count_and_quality_is_vorbisfile_s_own_sound)
{
    for (const uint32_t channels : { 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u }) {
        const Case at(std::to_string(channels) + " channels");
        const Sound sound = makeSound(44100, channels, 16, 40000);
        const Bytes file = encode(sound);
        prove(file, 44100, channels);
        Reason reason;
        CHECK_SAME(openTrack(file, reason)->frames(), sound.frames()); // exactly as many as went into the encoder
    }
    for (const uint32_t rate : { 8000u, 16000u, 22050u, 32000u, 48000u, 96000u })
        for (const float quality : { -0.1f, 0.4f, 1.0f }) {
            const Case at(std::to_string(rate) + " Hz, quality " + std::to_string(quality));
            prove(encode(makeSound(rate, 2, 16, 50000), { .quality = quality }), rate, 2);
        }
}

TEST(vorbis_a_beginning_to_be_dropped_and_a_recording_cut_out_of_a_stream)
{
    const Sound sound = makeSound(44100, 2, 16, 250000);
    const Format format { 44100, 2, usualLayout(2), SampleType::F32, 32, false };
    const Bytes file = encode(sound), whole = reference(file, 2);
    // The format's rule: when the first page counts less than it holds, the beginning is not part of the sound. (vorbisfile
    // takes it off wherever it stands when it hears of it, so it is no judge here.)
    proveExact(encode(sound, { .moved = -500 }), format, slice(whole, 8, 500, sound.frames()));
    proveExact(encode(sound, { .moved = 123456789 }), format, whole);
    const std::vector<size_t> pages = pagesOf(file);
    size_t first = 0; // the first page with sound
    while (granuleOf(file, pages[first]) <= 0)
        ++first;
    CHECK(pages.size() > first + 6);
    prove(withoutPages(file, first, first + 3), 44100, 2);
    prove(encode(makeSound(44100, 2, 16, 700)), 44100, 2); // all of the sound on one page
}

TEST(vorbis_a_damaged_place_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    const Bytes file = encode(makeLoud(44100, 2, 16, 200000)), wanted = reference(file, 2);
    // A packet may go on from the damaged page to the next, and the first one behind it has only a half of what it gives
    // together with the one before.
    proveGaps(file, wanted, marksOf(file), { .goneFirst = false }, 2048);
    proveGapBeforeTheLast(file, wanted, marksOf(file));
    const Bytes longer = encode(makeLoud(44100, 2, 16, 44100 * 13));
    proveLimit(longer, reference(longer, 2), marksOf(longer));
}

TEST(vorbis_damage_in_the_comments_costs_nothing)
{
    const Bytes file = encode(makeSound(44100, 2, 16, 20000)), wanted = reference(file, 2);
    const std::vector<size_t> pages = pagesOf(file); // the comments begin with the second page and end on the third
    CHECK(pages[2] - pages[1] > 60000);
    const Bytes broken = destroyed(file, pages[1] + 5000, pages[1] + 5100);
    proveExact(broken, { 44100, 2, usualLayout(2), SampleType::F32, 32, false }, wanted);
}

TEST(vorbis_cut_and_damaged_files_play_what_is_good_and_say_why_they_end)
{
    const Sound sound = makeSound(44100, 2, 16, 60000);
    const Bytes file = encode(sound), wanted = reference(file, 2);
    const std::vector<Mark> marks = marksOf(file);
    proveCuts(file, wanted);
    proveDamage(file, wanted, marks[0].at, mostLost(marks));
}

TEST(ogg_a_page_that_counts_to_where_no_recording_is_counts_nothing)
{
    const Bytes file = encode(makeSound(44100, 2, 16, 60000)), whole = unpacked(file);
    const std::vector<size_t> pages = pagesOf(file);
    const size_t last = pages[pages.size() - 2];
    const int64_t before = granuleOf(file, pages[pages.size() - 3]); // so far the pages before it reach
    CHECK(before > 480);
    for (const int64_t count : { std::numeric_limits<int64_t>::min() + 1, -(int64_t(1) << 50), int64_t(1) << 50, std::numeric_limits<int64_t>::max() }) {
        const Case at("a count of " + std::to_string(count));
        Bytes broken = file;
        const Bytes number = Writer().le(uint64_t(count), 8).data;
        std::copy(number.begin(), number.end(), broken.begin() + ptrdiff_t(last + 6));
        mendPages(broken);
        Reason reason;
        const auto track = openTrack(broken, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->frames(), before);
        const Bytes got = readOn(*track);
        CHECK_SAME(got.size(), size_t(before) * 8);
        checkBytes(slice(got, 8, 0, before - 480), slice(whole, 8, 0, before - 480), 8, "what is counted");
    }
}

TEST(vorbis_broken_files_harm_nobody)
{
    survive(encode(makeSound(44100, 2, 16, 9000)), 12000, mendPages);
    survive(encode(makeSound(48000, 6, 16, 5000), { .quality = 0.1f, .title = 10 }), 8000, mendPages);
}
