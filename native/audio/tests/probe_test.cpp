// What a file says of itself: its title and the like, its cover, how long it is. Read beside the song and never in its way.
#include "../src/probe.h"
#include "mp4.h"
#include "numbers.h"
#include "ogg.h"

using namespace srpss_audio;
using namespace test;

namespace {

const FileKind &kindOf(std::string_view name)
{
    for (const FileKind &kind : fileKinds())
        if (kind.name == name)
            return kind;
    fail("kinds of files", 0, "there is none called " + std::string(name));
}

Probed probed(const Bytes &file, bool cover = false)
{
    MemoryReader reader(file);
    return *probe(reader, cover, kNoStop);
}

// A PNG by its first bytes, and as long as is wished.
std::string png(uint32_t width, uint32_t height, size_t size = 3000, char fill = 'y')
{
    const Bytes head = Writer().text("\x89PNG\r\n\x1A\n").be(13, 4).text("IHDR").be(width, 4).be(height, 4).data;
    std::string all(head.begin(), head.end());
    all.resize(std::max(size, all.size()), fill);
    return all;
}

std::string shown(const std::vector<std::string> &texts)
{
    std::string all;
    for (const std::string &one : texts)
        all += "[" + one + "]";
    return all;
}

Sound little() { return makeLoud(48000, 2, 16, 4800); }

Bytes wavWith(const Bytes &tag) { return Writer().bytes(makeWav(little())).text("id3 ").le(tag.size(), 4).bytes(tag).data; }

Id3Frame text(const std::string &name, const std::string &value, uint8_t coding = 3)
{
    return { name, Writer().le(coding, 1).text(value).data };
}

Id3Frame wide(const std::string &name, const std::u16string &value, bool marked, bool big)
{
    Writer out;
    out.le(marked ? 1 : 2, 1);
    if (marked)
        out.be(big ? 0xFEFF : 0xFFFE, 2);
    for (const char16_t c : value)
        big ? out.be(c, 2) : out.le(c, 2);
    return { name, out.data };
}

Id3Frame picture(uint8_t shows, const std::string &file, const std::string &type = "image/png", const std::string &about = "", uint8_t coding = 0)
{
    return { "APIC", Writer().le(coding, 1).text(type).le(0, 1).le(shows, 1).text(about).le(0, 1).text(file).data };
}

// A tag of comments may hold a picture, written in letters.
std::string written(const std::string &file, const std::string &kind) { return "METADATA_BLOCK_PICTURE=" + inLetters(pictureBlock(file, kind)); }

// A note with a name of its own, in letters of 16 bits.
Id3Frame wideNote(const std::string &frame, const std::u16string &called, const std::u16string &value)
{
    return wide(frame, called + u'\0' + u'\xFEFF' + value, true, false);
}

Id3Frame rated(const std::string &frame, int byte) // who says so, how much, and how often it was played
{
    return { frame, Writer().text("who@where").le(0, 1).le(uint64_t(byte), 1).le(0, 4).data };
}

Id3Frame numbered(const std::string &frame, const std::string &by, const std::string &number)
{
    return { frame, Writer().text(by).le(0, 1).text(number).data };
}

// A number as MusicBrainz gives them, of one digit only.
std::string idOf(char digit)
{
    return std::string(8, digit) + "-" + std::string(4, digit) + "-" + std::string(4, digit) + "-" + std::string(4, digit) + "-" + std::string(12, digit);
}

const std::string kThai = "\xE0\xB9\x80\xE0\xB8\x9E\xE0\xB8\xA5\xE0\xB8\x87\xE0\xB8\x99\xE0\xB9\x89\xE0\xB8\xB3", kEmoji = "\xF0\x9F\x91\xA9\xE2\x80\x8D\xF0\x9F\x9A\x80\xF0\x9F\x98\x80";
const std::u16string kWideThai = u"\u0E40\u0E1E\u0E25\u0E07\u0E19\u0E49\u0E33", kWideEmoji = u"\U0001F469\u200D\U0001F680\U0001F600";

// Wants every note, and at the first one nobody needs any of it any more.
struct Satisfied final : TagListener {
    std::atomic<bool> stop { false };
    int heard = 0;
    void begin(TagKind) override { }
    bool wants(std::string_view, uint64_t) const override { return true; }
    void note(std::string_view, std::string_view) override { ++heard, stop.store(true); }
};

// How many notes are read of a file whose listener stops at the first one.
int heardOf(const Bytes &file)
{
    Satisfied who;
    Reason reason;
    CHECK(!Track::open(std::make_unique<Stoppable>(std::make_unique<MemoryReader>(file), Reading { who.stop }), reason, 0, &who));
    return who.heard;
}

// Ogg has what it says in its first two pages, with a checksum over each. 0: this is no Ogg.
size_t headPages(const Bytes &file)
{
    size_t at = 0;
    for (int page = 0; page < 2 && at + 27 <= file.size() && std::string(file.begin() + ptrdiff_t(at), file.begin() + ptrdiff_t(at + 4)) == "OggS"; ++page) {
        const size_t pieces = file[at + 26], lengths = at + 27;
        at = lengths + pieces;
        for (size_t i = 0; i < pieces; ++i)
            at += file[lengths + i];
    }
    return at;
}

} // namespace

TEST(every_format_says_what_it_is_called_and_shows_its_cover)
{
    const Sound sound = little();
    const std::string front = png(640, 480);
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        const Bytes plain = kind.make(sound, {});
        const Bytes told = kind.make(sound, { "TITLE=\xC3\x9C" "ber allem", "artist=Eine und/oder Andere", "ALBUM=Das Ganze", "ALBUMARTIST=Alle", "TRACKNUMBER=03/12",
                                              "DISCNUMBER=1", "DISCTOTAL=2", "DATE=2024-05-06", "GENRE=80", "COMPOSER=Jemand", "COMMENT=Gut.",
                                              kCover + ("=" + front), "REPLAYGAIN_TRACK_GAIN=-7.25 dB" });
        for (const bool wants : { false, true }) {
            const Probed is = probed(told, wants);
            const SongTexts &say = is.texts;
            CHECK(!is.trouble.failed());
            CHECK_SAME(say.title, "\xC3\x9C" "ber allem");
            CHECK_SAME(shown(say.artists), "[Eine und/oder Andere]"); // nobody takes a name apart
            CHECK_SAME(say.album, "Das Ganze");
            CHECK_SAME(shown(say.albumArtists), "[Alle]");
            CHECK_SAME(shown(say.composers), "[Jemand]");
            CHECK_SAME(shown(say.genres), kind.name == "WAV" || kind.name == "AIFF" ? "[Folk]" : "[80]"); // ID3's have numbers
            CHECK_SAME(say.comment, "Gut.");
            CHECK_SAME(say.date, "2024-05-06");
            CHECK(say.year == 2024 && say.track == 3 && say.tracks == 12 && say.disc == 1 && say.discs == 2);
            CHECK(is.cover && is.cover->isFront && is.cover->head.kind == PictureKind::Png);
            CHECK(is.cover->head.width == 640 && is.cover->head.height == 480 && is.cover->size == front.size());
            CHECK(wants ? is.cover->bytes == Bytes(front.begin(), front.end()) : is.cover->bytes.empty());
            // The song itself is what it is without all that.
            Reason reason;
            const auto track = openTrack(told, reason);
            CHECK_SAME(is.frames, track->frames());
            CHECK_SAME(int(is.codec), int(track->codec()));
            CHECK_SAME(is.format.rate, track->format().rate);
            CHECK_SAME(is.packed, probed(plain).packed);
        }
        checkBytes(unpacked(told), unpacked(plain), 1, "with and without the notes");
        const Probed bare = probed(plain);
        CHECK(!bare.cover && bare.texts.artists.empty() && bare.texts.year == -1 && bare.texts.track == -1);
        CHECK_SAME(bare.texts.title, kind.name == "AIFF" ? "abc" : ""); // the tests' AIFF has a chunk for its name
        // All of the file is sound but for its heads, so its size tells about how many bits a second has.
        // Vorbis' heads hold the tables that its sound is packed with, and are longer than so short a sound.
        const double one = 8.0 * 48000 / double(std::max<int64_t>(bare.frames, 1));
        CHECK(bare.bitRate() <= double(plain.size()) * one && bare.bitRate() > 0.2 * double(plain.size() - headPages(plain)) * one);
    }
}

TEST(asking_for_a_cover_s_size_reads_nothing_of_the_cover)
{
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        const size_t pages = kind.name == "Opus" || kind.name == "Vorbis" ? 4 * 65536 : 0; // Ogg's are read whole, for their checksums
        Notes notes { "TITLE=x", "COMMENT=" + std::string(20000, 'x') };
        const auto asked = [&](bool wants) {
            size_t count = 0;
            CountedReader reader(kind.make(little(), notes), count);
            CHECK(probe(reader, wants, kNoStop)->texts.title == "x");
            return count;
        };
        const size_t without = asked(false);
        notes.push_back(kCover + ("=" + png(500, 500, 900000)));
        const size_t with = asked(false);
        note(kind.name + ": " + std::to_string(without) + " bytes, with a cover " + std::to_string(with));
        CHECK(with <= without + pages + 6 * 32768); // looks at what stands beside it, and at its first bytes
        CHECK(asked(true) >= 900000);
    }
}

TEST(a_long_cover_in_an_ogg_file_is_stepped_over_however_its_pages_are_made)
{
    const std::string front = png(500, 400, 900000);
    for (const char *const name : { "Opus", "Vorbis" }) {
        const Bytes plain = unpacked(kindOf(name).make(little(), {}));
        // Words behind the cover are looked at, so they notice a page that is not where it was reckoned to be. Behind a cover
        // that is the last note of all only the packet's own end does.
        Notes notes { "TITLE=x", kCover + ("=" + front), "GENRE=behind it", "REPLAYGAIN_TRACK_GAIN=-7.25 dB" };
        const Bytes between = kindOf(name).make(little(), notes);
        std::rotate(notes.begin() + 1, notes.begin() + 2, notes.end());
        const Bytes atTheEnd = kindOf(name).make(little(), notes);
        const struct {
            const char *what;
            size_t pieces, room, odd; // of a page, behind the words, and of the ninth page
            bool isShort;             // little of the file is read
        } ways[] = {
            { "as libogg makes them", 255, 0, 255, true }, { "as mutagen makes them", 16, 0, 16, true }, { "with room behind the words", 16, 20000, 16, true },
            { "of one piece", 1, 0, 1, true }, { "one of them shorter", 255, 0, 100, false },
        };
        for (size_t one = 0; one < 2 * std::size(ways); ++one) {
            const auto &way = ways[one / 2];
            const Case at(std::string(name) + ", " + way.what + (one % 2 ? ", the cover last" : ""));
            const Bytes made = repaged(one % 2 ? atTheEnd : between, [&way](size_t number) { return number == 9 ? way.odd : way.pieces; }, way.room);
            const auto check = [&](const Bytes &what, bool wants) {
                size_t count = 0;
                CountedReader reader(what, count);
                const Probed is = *probe(reader, wants, kNoStop);
                CHECK(is.texts.title == "x" && shown(is.texts.genres) == "[behind it]" && !is.trouble.failed());
                CHECK(is.loudness.track.source == Loudness::Source::ReplayGain);
                CHECK(is.cover && is.cover->size == front.size() && is.cover->head.width == 500 && is.cover->head.height == 400);
                CHECK(!wants || is.cover->bytes == Bytes(front.begin(), front.end()));
                return count;
            };
            CHECK(check(made, false) < made.size() / 2 || !way.isShort);
            check(made, true);
            checkBytes(unpacked(made), plain, 1, "the sound");
            if (!way.isShort)
                continue;
            // Nobody has looked at the middle of the cover, so nobody has seen that it is broken.
            const Bytes broken = destroyed(made, made.size() / 2, made.size() / 2 + 50);
            check(broken, false);
            checkBytes(unpacked(broken), plain, 1, "the sound behind a broken cover");
        }
    }
}

TEST(id3_tags_tell_a_song_s_name_in_every_coding)
{
    const std::string name = "Gr\xC3\xB6\xC3\x9F" "e \xE2\x82\xAC \xF0\x9D\x84\x9E";
    const std::u16string letters = u"Gr\u00F6\u00DFe \u20AC \U0001D11E";
    const auto title = [](const Bytes &tag) { return probed(wavWith(tag)).texts.title; };
    CHECK_SAME(title(id3Tag(4, { text("TIT2", name) })), name);
    CHECK_SAME(title(id3Tag(3, { wide("TIT2", letters, true, false) })), name);
    CHECK_SAME(title(id3Tag(3, { wide("TIT2", letters, true, true) })), name);
    CHECK_SAME(title(id3Tag(4, { wide("TIT2", letters, false, true) })), name);
    CHECK_SAME(title(id3Tag(2, { wide("TT2", letters, true, false) })), name);
    // Where a tag names Latin-1, or nothing that there is, programs wrote what their Windows had, or UTF-8.
    for (const uint8_t coding : { uint8_t(0), uint8_t(7) }) {
        CHECK_SAME(title(id3Tag(3, { text("TIT2", "Caf\xE9 \x80 \x93x\x94", coding) })), "Caf\xC3\xA9 \xE2\x82\xAC \xE2\x80\x9Cx\xE2\x80\x9D");
        CHECK_SAME(title(id3Tag(3, { text("TIT2", name, coding) })), name);
    }
    // One that names UTF-8 means it: there every fault gets a mark.
    CHECK_SAME(title(id3Tag(4, { text("TIT2", "\xC3\x9C" "ber Caf\xE9 \xE2\x82x\xC3") })), "\xC3\x9C" "ber Caf\xEF\xBF\xBD \xEF\xBF\xBDx\xEF\xBF\xBD");
    CHECK_SAME(probed(kindOf("AAC").make(little(), { "\xA9nam=Caf\xE9 x" })).texts.title, "Caf\xEF\xBF\xBD x");
    CHECK_SAME(probed(kindOf("FLAC").make(little(), { "TITLE=Caf\xE9 x" })).texts.title, "Caf\xC3\xA9 x"); // these say nothing of it
    CHECK_SAME(title(id3Tag(4, { text("TIT2", " \x01" "ab\x07" "c \n") })), "abc");
    // Half of a letter that has two halves is no letter.
    CHECK_SAME(title(id3Tag(3, { wide("TIT2", { u'a', char16_t(0xD834), u'b' }, true, false) })), "a\xEF\xBF\xBD" "b");

    // Guards against taking the tag for sound, in all of it and in its frames.
    const Bytes plain = id3Tag(3, { wide("TIT2", letters, true, false), picture(3, png(7, 9) + std::string("\xFF\xE0\xFF\x00", 4)) });
    const auto guarded = [](const Bytes &bytes) {
        Bytes out;
        for (const uint8_t byte : bytes) {
            out.push_back(byte);
            if (byte == 0xFF)
                out.push_back(0);
        }
        return out;
    };
    const Bytes inside = guarded(Bytes(plain.begin() + 10, plain.end()));
    Id3Frame one = wide("TIT2", letters, true, false), two = picture(3, png(7, 9) + std::string("\xFF\xE0\xFF\x00", 4));
    one.body = guarded(one.body), one.flags = 2;
    two.body = joined({ safe32(two.body.size()), guarded(two.body) }), two.flags = 3;
    for (const Bytes &tag : { Writer().text("ID3").le(3, 1).le(0, 1).le(0x80, 1).bytes(safe32(inside.size())).bytes(inside).data, id3Tag(4, { one, two }) }) {
        const Probed is = probed(wavWith(tag), true);
        CHECK_SAME(is.texts.title, name);
        CHECK(is.cover && is.cover->head.width == 7 && is.cover->head.height == 9);
        CHECK(is.cover->bytes.size() == 3004 && is.cover->bytes[3001] == 0xE0 && is.cover->bytes[3003] == 0);
    }
}

TEST(what_a_tag_says_several_times_stays_apart_and_its_numbers_become_words)
{
    const auto texts = [](int version, const std::vector<Id3Frame> &frames) { return probed(wavWith(id3Tag(version, frames))).texts; };
    const std::string zero(1, '\0');
    SongTexts say = texts(4, { text("TPE1", "One" + zero + "Two" + zero + zero + "One"), text("TPE2", "AC/DC; Others"), text("TCON", "17" + zero + "Mine" + zero + "(4)"),
                               text("TRCK", "7"), text("TPOS", "2/0"), text("TDRC", "1999-03"), text("TDRL", "2020"), text("TYER", "1901") });
    CHECK_SAME(shown(say.artists), "[One][Two]");
    CHECK_SAME(shown(say.albumArtists), "[AC/DC][Others]");
    CHECK_SAME(say.artist + "|" + say.albumArtist, "One, Two|AC/DC; Others");
    CHECK_SAME(shown(say.genres), "[Rock][Mine][Disco]");
    CHECK(say.track == 7 && say.tracks == -1 && say.disc == 2 && say.discs == -1 && say.year == 1999);
    CHECK_SAME(say.date, "1999-03");
    // Under two names a tag may say the same twice: the better one counts, wherever it stands.
    CHECK_SAME(shown(texts(4, { text("TPE1", "One"), textFrame("ARTIST=Three") }).artists), "[One]");
    CHECK_SAME(shown(texts(4, { textFrame("ARTIST=Three"), text("TPE1", "One") }).artists), "[One]");
    say = texts(3, { text("TCON", "(17)(4)Eurodisco"), text("TYER", "2003"), text("TDAT", "2508"), text("TRCK", "A1") });
    CHECK_SAME(shown(say.genres), "[Rock][Disco][Eurodisco]");
    CHECK_SAME(say.date, "2003-08-25");
    CHECK_SAME(say.track, -1);
    CHECK_SAME(shown(texts(3, { text("TCON", "((Live) at home") }).genres), "[(Live) at home]");
    // A comment has a name when a program wrote it for itself.
    const auto comment = [](const std::string &name, const std::string &value) { return Id3Frame { "COMM", Writer().le(3, 1).text("eng").text(name).le(0, 1).text(value).data }; };
    CHECK_SAME(texts(4, { comment("iTunPGAP", "0"), comment("", "Heard twice.") }).comment, "Heard twice.");
    CHECK_SAME(texts(4, { comment("iTunPGAP", "0") }).comment, "");

    // A second tag fills what the first one leaves open, note by note, and the oldest kind comes last.
    const Bytes flac = kindOf("FLAC").make(little(), { "TITLE=Own" }), in = id3Tag(4, { text("TIT2", "Another"), text("TPE1", "Singer") });
    const auto padded = [](const std::string &value, size_t n) { return value + std::string(n - value.size(), '\0'); };
    const Bytes last = Writer().text("TAG" + padded("Short", 30) + padded("Nobody", 30) + std::string("Of 30 letters which end he\xC3\xA4 \xC3\xA4").substr(0, 30) + "1987"
                                     + padded("Old", 28)).le(0, 1).le(9, 1).le(17, 1).data;
    say = probed(joined({ in, flac, apeTag({ "Year=1990" }), last })).texts;
    CHECK_SAME(say.title, "Own");
    CHECK_SAME(shown(say.artists), "[Singer]");
    CHECK_SAME(say.date, "1990");
    CHECK_SAME(say.album, "Of 30 letters which end he\xC3\xA4"); // nobody shows half a letter
    CHECK_SAME(say.comment, "Old");
    CHECK_SAME(shown(say.genres), "[Rock]");
    CHECK_SAME(say.track, 9);
}

TEST(a_note_called_name_is_a_title_in_an_aiff_only)
{
    CHECK_SAME(probed(kindOf("FLAC").make(little(), { "NAME=Of a thing", "TITLE=Right" })).texts.title, "Right");
    CHECK_SAME(probed(kindOf("FLAC").make(little(), { "NAME=Of a thing" })).texts.title, "");
    CHECK_SAME(probed(wavWith(id3Tag(4, { textFrame("NAME=Of a thing"), text("TIT2", "Right") }))).texts.title, "Right");
    // All chunks of a file are one tag, so many of them leave room for its name.
    const Bytes plain = kindOf("AIFF").make(little(), {});
    Writer notes;
    for (int i = 0; i < 40; ++i)
        notes.text("ANNO").be(2, 4).text("n" + std::to_string(i % 10));
    const Bytes file = joined({ Bytes(plain.begin(), plain.begin() + 12), notes.data, Bytes(plain.begin() + 12, plain.end()) });
    const SongTexts say = probed(file).texts;
    CHECK_SAME(say.title + "," + say.comment, "abc,n0");
    checkBytes(unpacked(file), unpacked(plain), 1, "the sound");
}

TEST(the_single_names_stand_beside_how_somebody_is_credited)
{
    const auto texts = [](int version, const std::vector<Id3Frame> &frames) { return probed(wavWith(id3Tag(version, frames))).texts; };
    const struct {
        const char *credit, *list, *names;
    } rows[] = {
        { "One feat. Two", "One; Two", "[One][Two]" },
        { "One feat. Two", "One/Two", "[One][Two]" },          // the credit shows that they are two
        { "AC/DC feat. Two", "AC/DC/Two", "[AC/DC][Two]" },    // and that this one is one
        { "AC/DC", "AC/DC", "[AC/DC]" },
        { "One & Two", "One/Three", "[One/Three]" },           // it does not know them all: nobody guesses
        { "Tyler, the Creator", "", "[Tyler, the Creator]" },
        { "One;Two; One", "", "[One][Two]" },
        { "", "One; Two", "[One][Two]" },
    };
    for (const auto &row : rows) {
        const Case at(std::string(row.credit) + " | " + row.list);
        std::vector<Id3Frame> frames;
        if (*row.credit)
            frames.push_back(text("TPE1", row.credit));
        if (*row.list)
            frames.push_back(textFrame(std::string("Artists=") + row.list));
        const SongTexts say = texts(3, frames);
        CHECK_SAME(shown(say.artists), row.names);
        CHECK_SAME(say.artist, *row.credit ? row.credit : "One, Two");
    }
    const SongTexts mp4 = probed(kindOf("AAC").make(little(), { "\xA9" "ART=One feat. Two", "ARTISTS=One|Two" })).texts;
    CHECK_SAME(mp4.artist + shown(mp4.artists), "One feat. Two[One][Two]");
    // A list in one tag says nothing of who is credited in another.
    const Bytes two = joined({ id3Tag(4, { text("TPE1", "Me") }), kindOf("MP3").make(little(), {}), apeTag({ "Artists=You" }) });
    CHECK_SAME(shown(probed(two).texts.artists), "[Me]");
}

TEST(what_a_song_is_sorted_by_and_when_it_came_out_first_is_told)
{
    const auto told = [](const SongTexts &say) {
        return say.titleSort + "|" + say.artistSort + "|" + say.albumSort + "|" + say.albumArtistSort + "|" + say.composerSort + "|" + say.originalDate + "|"
            + (say.isCompilation ? "yes" : "no");
    };
    const auto texts = [](int version, const std::vector<Id3Frame> &frames) { return probed(wavWith(id3Tag(version, frames))).texts; };
    CHECK_SAME(told(texts(4, { text("TSOT", "Song, A"), text("TSOP", "Beatles, The"), text("TSOA", "Album, An"), text("TSO2", "Others, The"), text("TSOC", "Bach, J. S."),
                               text("TDOR", "1968-11-22"), text("TCMP", "1") })),
               "Song, A|Beatles, The|Album, An|Others, The|Bach, J. S.|1968-11-22|yes");
    CHECK_SAME(told(texts(3, { text("TORY", "1968"), textFrame("ORIGINALYEAR=1970"), text("TCMP", "0") })), "|||||1968|no");
    CHECK_SAME(told(probed(kindOf("FLAC").make(little(), { "TITLESORT=a", "ARTISTSORT=b", "ALBUMSORT=c", "ALBUMARTISTSORT=d", "COMPOSERSORT=e", "ORIGINALDATE=1999-01",
                                                           "ORIGINALYEAR=1999", "COMPILATION=1" })).texts), "a|b|c|d|e|1999-01|yes");
    CHECK_SAME(told(probed(kindOf("AAC").make(little(), { "sonm=a", "soar=b", "soal=c", "soaa=d", "soco=e", "cpil=1" })).texts), "a|b|c|d|e||yes");
    CHECK_SAME(told(probed(kindOf("AAC").make(little(), { "cpil=0" })).texts), "||||||no");
}

TEST(every_kind_of_tag_tells_what_hangs_on_a_song_beside_its_names)
{
    const std::string zero(1, '\0');
    // The names that taggers give MusicBrainz' numbers in ID3 and in MP4, and those of all others. One song may have several artists.
    const auto worded = [](const std::string &between) {
        return Notes { "MusicBrainz Release Track Id=" + idOf('b'), "MusicBrainz Album Id=" + idOf('C'), "MusicBrainz Release Group Id=" + idOf('d'),
                       "MusicBrainz Artist Id=" + idOf('e') + between + idOf('f'), "MusicBrainz Album Artist Id=" + idOf('e') };
    };
    const Notes others { "MUSICBRAINZ_TRACKID=" + idOf('A'), "MUSICBRAINZ_RELEASETRACKID=" + idOf('b'), "MUSICBRAINZ_ALBUMID=" + idOf('C'),
                         "MUSICBRAINZ_RELEASEGROUPID=" + idOf('d'), "MUSICBRAINZ_ALBUMARTISTID=" + idOf('e') };
    const auto both = [](Notes notes, const Notes &more) {
        notes.insert(notes.end(), more.begin(), more.end());
        return notes;
    };
    const auto tagged = [](int version, std::vector<Id3Frame> frames, const Notes &notes) {
        for (const std::string &one : notes)
            frames.push_back(textFrame(one, version == 2 ? "TXX" : "TXXX"));
        return wavWith(id3Tag(version, frames));
    };
    const std::string by = "http://musicbrainz.org";
    const Bytes wideWords = Writer().le(1, 1).text("eng").be(0xFFFE, 2).le(0, 2).be(0xFFFE, 2).le(0x0E01, 2).data;
    const Notes comments = both({ "TITLE=" + kThai, "MOOD=" + kEmoji, "RATING=80", "LYRICS=la la", "MUSICBRAINZ_ARTISTID=" + idOf('e'),
                                  "MUSICBRAINZ_ARTISTID=" + idOf('f') }, others);
    const Notes ape = both({ "Title=" + kThai, "Mood=" + kEmoji, "FMPS_RATING=0.8", "Lyrics=la la", "MUSICBRAINZ_ARTISTID=" + idOf('e') + "; " + idOf('f') }, others);
    const struct {
        const char *name;
        Bytes file;
    } rows[] = {
        { "ID3 2.2", tagged(2, { wide("TT2", kWideThai, true, false), wideNote("TXX", u"MOOD", kWideEmoji), rated("POP", 196),
                                 { "ULT", Writer().text(zero + "eng" + zero + "la la").data }, numbered("UFI", by, idOf('A')) }, worded("/")) },
        { "ID3 2.3", tagged(3, { wide("TIT2", kWideThai, true, false), wideNote("TXXX", u"MOOD", kWideEmoji), rated("POPM", 196), { "USLT", wideWords },
                                 numbered("UFID", by, idOf('A')) }, worded("/")) },
        { "ID3 2.4", tagged(4, { text("TIT2", kThai), text("TMOO", kEmoji), rated("POPM", 196),
                                 { "SYLT", Writer().text(zero + "eng\x02\x01" + zero + "la" + zero).be(1000, 4).data }, numbered("UFID", by, idOf('A')) }, worded(zero)) },
        { "MP4", kindOf("AAC").make(little(), both({ "\xA9nam=" + kThai, "MOOD=" + kEmoji, "rate=80", "\xA9lyr=la la", "MusicBrainz Track Id=" + idOf('A') }, worded("|"))) },
        { "FLAC", kindOf("FLAC").make(little(), comments) },
        { "Vorbis", kindOf("Vorbis").make(little(), comments) },
        { "Opus", kindOf("Opus").make(little(), comments) },
        { "Monkey's Audio", kindOf("Monkey's Audio").make(little(), ape) },
        { "WavPack", kindOf("WavPack").make(little(), ape) },
        { "MP3 with an APE tag", kindOf("MP3").make(little(), ape) },
    };
    for (const auto &row : rows) {
        const Case at(row.name);
        const SongTexts say = probed(row.file).texts;
        CHECK_SAME(say.title, kThai);
        CHECK_SAME(shown(say.moods), "[" + kEmoji + "]");
        CHECK_SAME(say.rating, 80);
        CHECK(say.hasLyrics);
        CHECK_SAME(say.recordingId, idOf('a')); // in small letters, whoever wrote it
        CHECK_SAME(say.releaseTrackId, idOf('b'));
        CHECK_SAME(say.releaseId, idOf('c'));
        CHECK_SAME(say.releaseGroupId, idOf('d'));
        CHECK_SAME(shown(say.artistIds), "[" + idOf('e') + "][" + idOf('f') + "]");
        CHECK_SAME(shown(say.albumArtistIds), "[" + idOf('e') + "]");
    }

    // Where nothing is written nothing is told: a frame for words that has none, somebody else's number, and what is no number.
    const auto isBare = [](const SongTexts &say) {
        return say.moods.empty() && say.rating == -1 && !say.hasLyrics && say.recordingId.empty() && say.releaseId.empty() && say.artistIds.empty();
    };
    CHECK(isBare(probed(wavWith({})).texts));
    CHECK(isBare(probed(wavWith(id3Tag(3, { { "USLT", Writer().text(zero + "eng" + zero).data }, rated("POPM", 0), numbered("UFID", "http://elsewhere.org", idOf('a')),
                                            textFrame("MusicBrainz Album Id=" + idOf('g')), textFrame("MusicBrainz Artist Id=somebody, whose name has more letters than it") }))).texts));
}

TEST(a_rating_is_told_on_one_scale_whoever_wrote_it)
{
    const auto inId3 = [](int byte) { return probed(wavWith(id3Tag(3, { rated("POPM", byte) }))).texts.rating; };
    const struct {
        int byte, rating;
    } rows[] = {
        { 0, -1 }, { 1, 20 }, { 31, 20 }, { 32, 40 }, { 95, 40 }, { 96, 60 }, { 159, 60 }, { 160, 80 }, { 223, 80 }, { 224, 100 }, { 255, 100 },
        { 64, 40 }, { 128, 60 }, { 196, 80 }, { 252, 100 },                        // whole stars, as most players write them
        { 13, 10 }, { 54, 30 }, { 118, 50 }, { 186, 70 }, { 242, 90 },             // and a half to four and a half of MusicBee's and MediaMonkey's
        { 51, 20 }, { 102, 40 }, { 153, 60 }, { 204, 80 },                         // Picard's, under its user's own name
    };
    for (const auto &row : rows) {
        const Case at("the byte " + std::to_string(row.byte));
        CHECK_SAME(inId3(row.byte), row.rating);
    }
    for (int star = 0; star <= 5; ++star) { // Picard's: 51 for each
        const Case at(std::to_string(star) + " stars of Picard's");
        const std::string said = std::string("users@musicbrainz.org") + '\0' + char(51 * star) + std::string(4, '\0');
        CHECK_SAME(probed(wavWith(id3Tag(3, { { "POPM", Writer().text(said).data } }))).texts.rating, star ? 20 * star : -1);
    }
    for (const int tenth : { 1, 5, 9 }) { // whoever has Picard give more than five of them has other shares
        const std::string said = std::string("users@musicbrainz.org") + '\0' + char((255 * tenth + 5) / 10) + std::string(4, '\0');
        CHECK_SAME(probed(wavWith(id3Tag(3, { { "POPM", Writer().text(said).data } }))).texts.rating, 10 * tenth);
    }
    CHECK_SAME(probed(wavWith(id3Tag(3, { { "POPM", Writer().text("who@where").data } }))).texts.rating, -1); // it ends before it says anything
    const struct {
        Notes notes;
        int rating;
    } words[] = {
        { { "RATING=1" }, 20 }, { { "RATING=5" }, 100 }, { { "RATING=6" }, 6 }, { { "RATING=90" }, 90 }, { { "RATING=100" }, 100 },
        { { "RATING=0" }, -1 }, { { "RATING=101" }, -1 }, { { "RATING=good" }, -1 },
        { { "FMPS_RATING=0.9" }, 90 }, { { "FMPS_RATING=1" }, 100 }, { { "FMPS_RATING=0.0" }, -1 }, { { "FMPS_RATING=1.5" }, -1 },
        { { "RATING=0.8" }, 80 }, { { "RATING=1.0" }, 100 }, { { "RATING=0.0" }, -1 }, { { "RATING=4.5" }, 90 }, { { "RATING=3.0" }, 60 },
        { { "RATING:me@home=0.6" }, 60 }, { { "rating:\xC3\xBC@\xE6\x9D\xB1=1.0" }, 100 }, { { "RATINGS=3" }, -1 }, { { "RATING=nan" }, -1 },
        { { "RATING:me@home=0.2", "RATING=0.6" }, 60 }, { { "RATING=0.6", "RATING:me@home=0.2" }, 60 },
        { { "RATING=4", "FMPS_RATING=0.7" }, 70 }, { { "FMPS_RATING=0.7", "RATING=4" }, 70 }, // the finer one
    };
    for (const auto &row : words) {
        const Case at(shown(row.notes));
        CHECK_SAME(probed(kindOf("FLAC").make(little(), row.notes)).texts.rating, row.rating);
    }
}

TEST(half_stars_are_the_same_from_every_kind_of_tag)
{
    const int bytes[] = { 13, 1, 54, 64, 118, 128, 186, 196, 242, 255 };
    for (int half = 1; half <= 10; ++half) {
        const Case at(std::to_string(half) + " halves");
        const std::string stars = std::to_string(half / 2) + (half % 2 ? ".5" : ".0"), share = half == 10 ? "1.0" : "0." + std::to_string(half);
        CHECK_SAME(probed(wavWith(id3Tag(3, { rated("POPM", bytes[half - 1]) }))).texts.rating, half * 10);
        for (const char *const name : { "FLAC", "Opus", "Vorbis" }) {
            CHECK_SAME(probed(kindOf(name).make(little(), { "RATING:me@home=" + share })).texts.rating, half * 10);
            if (half > 2) // up to there it reads as a share of all
                CHECK_SAME(probed(kindOf(name).make(little(), { "RATING=" + stars })).texts.rating, half * 10);
        }
    }
}

TEST(an_ape_tag_comes_first_where_the_format_has_no_other)
{
    for (const char *const name : { "Monkey's Audio", "WavPack", "MP3" }) {
        const Case at(name);
        const Bytes file = joined({ id3Tag(4, { text("TIT2", "Of ID3") }), kindOf(name).make(little(), {}), apeTag({ "Title=Of APE" }) });
        CHECK_SAME(probed(file).texts.title, std::string(name) == "MP3" ? "Of ID3" : "Of APE");
    }
}

TEST(mp4_items_and_the_chunks_of_wav_tell_a_song_s_name)
{
    SongTexts say = probed(kindOf("AAC").make(little(), { "\xA9nam=Lied", "\xA9" "ART=One|Two", "aART=All", "\xA9" "alb=Whole", "trkn=3/12", "disk=1/0", "\xA9" "day=2011-02-03T08:00:00Z",
                                                          "gnre=18", "\xA9wrt=She", "\xA9" "cmt=So" })).texts;
    CHECK_SAME(say.title + "," + shown(say.artists) + shown(say.albumArtists) + say.album + shown(say.genres) + shown(say.composers) + say.comment,
               "Lied,[One][Two][All]Whole[Rock][She]So");
    CHECK(say.track == 3 && say.tracks == 12 && say.disc == 1 && say.discs == -1 && say.year == 2011);
    // An item may be in letters of 16 bits, and says so: 2 where UTF-8 has 1.
    Bytes wideItem = kindOf("AAC").make(little(), { "\xA9nam=" + std::string("\0G\0r\0\xF6\x20\xAC", 8) });
    const Bytes item = Writer().text("\xA9nam").data;
    const auto place = std::search(wideItem.begin(), wideItem.end(), item.begin(), item.end());
    CHECK(wideItem.end() - place > 20 && place[15] == 1);
    place[15] = 2;
    CHECK_SAME(probed(wideItem).texts.title, "Gr\xC3\xB6\xE2\x82\xAC");

    Writer list;
    list.text("INFO");
    for (const std::string &one : Notes { "INAM=Song", "IART=Me", "IPRD=Album", "ITRK=4", "ICRD=2001", "IGNR=Folk", "ICMT=Yes", "ISFT=nobody asks" }) {
        const auto [name, value] = halves(one);
        list.text(name).le(value.size() + 1, 4).text(value).le(0, 1 + int(value.size() + 1) % 2);
    }
    const Bytes wav = Writer().bytes(makeWav(little())).text("LIST").le(list.data.size(), 4).bytes(list.data).data;
    say = probed(wav).texts;
    CHECK_SAME(say.title + "," + shown(say.artists) + say.album + "," + say.date + shown(say.genres) + say.comment, "Song,[Me]Album,2001[Folk]Yes");
    CHECK_SAME(say.track, 4);
    checkBytes(unpacked(wav), little().stored(), 4, "the sound");
}

TEST(the_front_cover_comes_before_every_other_picture)
{
    const auto cover = [](const std::vector<Id3Frame> &frames) { return probed(wavWith(id3Tag(3, frames)), true).cover; };
    const auto width = [&](const std::vector<Id3Frame> &frames) {
        const auto found = cover(frames);
        return found ? int(found->head.width) : 0;
    };
    CHECK_SAME(width({ picture(1, png(32, 32)), picture(4, png(4, 4)), picture(0, png(5, 5)), picture(3, png(3, 3)), picture(3, png(9, 9)) }), 3);
    CHECK_SAME(width({ picture(1, png(32, 32)), picture(4, png(4, 4)), picture(0, png(5, 5)) }), 5);
    CHECK_SAME(width({ picture(3, "http://a.b/c.png", "-->"), picture(4, png(4, 4)) }), 4); // that one is elsewhere
    CHECK_SAME(width({ picture(3, std::string(500, 'x')), picture(8, png(8, 8), "image/png", "a word") }), 8);
    CHECK(!cover({ picture(3, std::string(500, 'x')) }) && !cover({ { "APIC", { 0 } } }) && !cover({ { "APIC", Bytes(900, 'i') } }));

    // Version 2 names the kind of file with three letters.
    const Id3Frame old { "PIC", Writer().le(0, 1).text("PNG").le(3, 1).text("a word").le(0, 1).text(png(22, 11)).data };
    const Probed two = probed(wavWith(id3Tag(2, { old })), true);
    CHECK(two.cover && two.cover->isFront && two.cover->head.width == 22 && two.cover->bytes.size() == 3000);

    // In an APE tag the item's name says what it shows.
    const auto apart = [](const std::string &name, uint32_t across) { // another name, of as many letters
        Bytes tag = apeTag({ kCover + ("=" + png(across, 7)) });
        const std::string front = "(Front)";
        std::copy(name.begin(), name.end(), std::search(tag.begin(), tag.end(), front.begin(), front.end()));
        return probed(joined({ kindOf("FLAC").make(little(), {}), tag })).cover;
    };
    const auto front = apart("(Front)", 70), other = apart("(Other)", 80);
    CHECK(front && front->isFront && front->head.width == 70);
    CHECK(other && !other->isFront && other->head.width == 80);

    // FLAC's block: one that names no kind of file is shown by its own first bytes, and "-->" says that it is elsewhere.
    const auto block = [](const std::string &kind) { return probed(kindOf("FLAC").make(little(), { written(png(12, 6), kind) })).cover; };
    for (const char *const kind : { "", "PNG", "image/png" })
        CHECK(block(kind) && block(kind)->head.width == 12);
    CHECK(!block("-->"));

    // How large each kind of picture is, by its own head.
    const auto sized = [&](const Bytes &head, PictureKind kind, uint32_t across, uint32_t down) {
        std::string file(head.begin(), head.end());
        file.resize(file.size() + 200, 'z');
        const auto found = cover({ picture(3, file) });
        CHECK(found && found->head.kind == kind && found->bytes.size() == file.size());
        CHECK_SAME(found->head.width, across);
        CHECK_SAME(found->head.height, down);
    };
    const Bytes piece = Writer().be(0xFFE1, 2).be(40002, 2).bytes(Bytes(40000, 'e')).data; // of a camera, or a profile of colours
    sized(Writer().be(0xFFD8, 2).bytes(piece).bytes(piece).be(0xFFFF, 2).be(0xC2, 1).be(17, 2).be(8, 1).be(600, 2).be(800, 2).data, PictureKind::Jpeg, 800, 600);
    sized(Writer().be(0xFFD8, 2).be(0xFFDA, 2).data, PictureKind::Jpeg, 0, 0);
    sized(Writer().text("GIF89a").le(40, 2).le(30, 2).data, PictureKind::Gif, 40, 30);
    sized(Writer().text("BM").le(0, 12).le(40, 4).le(64, 4).le(uint32_t(-48), 4).data, PictureKind::Bmp, 64, 48);
    sized(Writer().text("RIFF").le(0, 4).text("WEBPVP8 ").le(0, 7).be(0x9D012A, 3).le(320, 2).le(200, 2).data, PictureKind::WebP, 320, 200);
    sized(Writer().text("RIFF").le(0, 4).text("WEBPVP8L").le(0, 4).be(0x2F, 1).le(299 | (149 << 14), 4).data, PictureKind::WebP, 300, 150);
    sized(Writer().text("RIFF").le(0, 4).text("WEBPVP8X").le(0, 8).le(1919, 3).le(1079, 3).data, PictureKind::WebP, 1920, 1080);
}

TEST(what_a_file_says_has_its_limits)
{
    // Too long a text is no title, and behind it goes on what is wanted. The memory asked for stays small, too.
    const FileKind &flac = kindOf("FLAC");
    const std::string longest(65530, 'x');
    CHECK_SAME(probed(flac.make(little(), { "TITLE=" + longest })).texts.title.size(), longest.size());
    SongTexts say = probed(flac.make(little(), { "TITLE=" + longest + "123456789", "ALBUM=there" })).texts;
    CHECK_SAME(say.title + say.album, "there");
    Notes many;
    for (int i = 0; i < 300; ++i)
        many.push_back("ARTIST=" + std::to_string(i));
    CHECK_SAME(probed(flac.make(little(), many)).texts.artists.size(), size_t(100));
    many.assign(40, {});
    for (size_t i = 0; i < many.size(); ++i)
        many[i] = "ARTIST=" + std::string(60000, char('a' + i % 26)) + std::to_string(i);
    CHECK_SAME(probed(flac.make(little(), many)).texts.artists.size(), size_t(17)); // a megabyte in all

    // Sixteen tags in one file are read, and no more.
    const auto list = [](const std::string &name) { return Writer().text("LIST").le(4 + 8 + 2, 4).text("INFO" + name).le(2, 4).text("x").le(0, 1).data; };
    for (const size_t before : { size_t(15), size_t(16) }) {
        Bytes wav = makeWav(little());
        for (size_t i = 0; i < before; ++i)
            wav = joined({ wav, list("ICMT") });
        CHECK_SAME(probed(joined({ wav, list("INAM") })).texts.title, before < 16 ? "x" : "");
    }

    const Bytes file = flac.make(little(), {});
    const size_t most = 32u << 20;
    const Probed is = probed(joined({ file, apeTag({ kCover + ("=" + png(6, 6, most)) }) }), true);
    CHECK(is.cover && is.cover->bytes.size() == most);
    CHECK(!probed(joined({ file, apeTag({ kCover + ("=" + png(6, 6, most + 1)) }) }), true).cover);
    // A tag that speaks of more than the file has says nothing.
    Bytes tag = id3Tag(4, { picture(3, png(6, 6)), text("TIT2", "behind") });
    tag[10 + 4] = 0x7F; // the picture's length
    watch::largest = 0;
    say = probed(wavWith(tag), true).texts;
    CHECK_SAME(say.title, "");
    CHECK(watch::largest < 4u << 20);
}

TEST(a_damaged_tag_tells_what_is_whole_and_harms_nobody)
{
    const Notes notes { "TITLE=\xC3\x9C" "ber", "ARTIST=Wer", "TRACKNUMBER=3/12", kCover + ("=" + png(64, 48, 700)), "GENRE=(17)", "COMMENT=" + std::string(300, 'c') };
    const auto isGood = [](const std::string &one) { return one.size() <= 65536 && readable(one) == one; };
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        const Bytes file = kind.make(makeSound(48000, 1, 16, 1200), notes);
        // One wrong byte in a page of Ogg, and nobody knows what else in it is wrong: such a file tells all or nothing. So in half
        // of them the damage stands behind the pages with the notes, and there nothing of these may be lost.
        const size_t heads = headPages(file);
        const Bytes front(file.begin(), file.begin() + ptrdiff_t(heads)), rest(file.begin() + ptrdiff_t(heads), file.end());
        int titles = 0, covers = 0;
        const int done = rounds(file.size(), std::max(effort(), 200), [&](Random &random, int i) { // one takes half a millisecond
            watch::largest = 0;
            const bool isSpared = heads > 0 && i % 4 < 2;
            const Probed is = probed(isSpared ? joined({ front, harmed(rest, random) }) : harmed(file, random), i % 2 == 0);
            const SongTexts &say = is.texts;
            CHECK(isGood(say.title) && isGood(say.album) && isGood(say.comment) && isGood(say.date));
            for (const auto *all : { &say.artists, &say.genres })
                CHECK(std::all_of(all->begin(), all->end(), isGood));
            CHECK(!is.cover || is.cover->bytes.size() == (i % 2 == 0 ? is.cover->size : 0));
            CHECK((is.format.rate > 0) != (is.trouble.failed() && is.frames <= 0) || is.format.rate > 0);
            CHECK(watch::largest < 64u << 20);
            const bool hasTitle = say.title == "\xC3\x9C" "ber", hasCover = is.cover.has_value();
            if (heads > 0)
                CHECK(hasTitle == hasCover && (hasTitle || (say.title.empty() && !isSpared)));
            titles += hasTitle, covers += hasCover;
        });
        note(kind.name + ": of " + std::to_string(done) + " files " + std::to_string(titles) + " with their title, " + std::to_string(covers) + " with a cover");
        CHECK(titles > done / 4 && covers > done / 4);
    }
}

TEST(a_probe_can_be_stopped_and_says_why_a_file_cannot_be_played)
{
    MemoryReader reader(kindOf("WAV").make(little(), { "TITLE=x" }));
    const std::atomic<bool> stop { true };
    CHECK(!probe(reader, true, stop));
    // What is no song may still have a tag in front of it.
    const Probed is = probed(joined({ id3Tag(4, { text("TIT2", "Name") }), Bytes(5000, 'x') }));
    CHECK(is.format.rate == 0 && is.trouble.fault == Fault::NotThisFormat && is.texts.title == "Name" && is.bitRate() == 0.0);
    CHECK_SAME(probed(Bytes()).texts.title, "");
}

TEST(whoever_stops_does_not_wait_for_notes_that_are_in_memory_already)
{
    const std::vector<Id3Frame> frames(500, text("TIT2", "one of them"));
    CHECK_SAME(heardOf(wavWith(id3Tag(3, frames, 0x80))), 1); // guarded as a whole, so all of it is made plain first
}

TEST(whoever_stops_does_not_wait_for_the_notes_of_an_ogg_file)
{
    for (const char *const name : { "Vorbis", "Opus" }) {
        const Case at(name);
        CHECK_SAME(heardOf(kindOf(name).make(little(), Notes(500, "COMMENT=one of them"))), 1);
    }
}

TEST(a_song_of_several_parts_is_as_long_as_all_of_them)
{
    const Sound one = makeLoud(44100, 2, 16, 40960), two = makeLoud(48000, 2, 16, 48000);
    const Probed is = probed(makeChangingFlac({ one, two }));
    CHECK_SAME(is.frames, one.frames() + 44100);
    CHECK_SAME(is.format.rate, 44100u);
    CHECK(is.bitRate() > 0.0);
}
