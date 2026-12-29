#include "song_notes.h"

#include <algorithm>
#include <charconv>
#include <iterator>

namespace srpss_audio {

namespace {

constexpr size_t kMostText = 65536; // bytes of one
constexpr size_t kMostTexts = 100;  // of one kind in one tag
constexpr size_t kMostTags = 16;

// Every name under which a tag says something we want, in any case. The names of all kinds of tags stand together: none of them
// means two things. A lower order is the better one, where a tag says the same twice.
constexpr struct Known {
    std::string_view name;
    SongNotes::Field field;
    int order;
} kKnown[] = {
    // ID3's frames, first as version 2 calls them
    { "TT2", SongNotes::Title, 1 }, { "TIT2", SongNotes::Title, 1 }, { "TP1", SongNotes::Artist, 1 }, { "TPE1", SongNotes::Artist, 1 },
    { "TP2", SongNotes::AlbumArtist, 1 }, { "TPE2", SongNotes::AlbumArtist, 1 }, { "TAL", SongNotes::Album, 1 }, { "TALB", SongNotes::Album, 1 },
    { "TRK", SongNotes::Track, 1 }, { "TRCK", SongNotes::Track, 1 }, { "TPA", SongNotes::Disc, 1 }, { "TPOS", SongNotes::Disc, 1 },
    { "TDRC", SongNotes::Date, 1 }, { "TYE", SongNotes::Date, 2 }, { "TYER", SongNotes::Date, 2 }, { "TDRL", SongNotes::Date, 3 },
    { "TDA", SongNotes::DayAndMonth, 1 }, { "TDAT", SongNotes::DayAndMonth, 1 }, { "TCO", SongNotes::Genre, 1 }, { "TCON", SongNotes::Genre, 1 },
    { "TCM", SongNotes::Composer, 1 }, { "TCOM", SongNotes::Composer, 1 }, { "COM", SongNotes::Comment, 1 }, { "COMM", SongNotes::Comment, 1 },
    // MP4's items
    { "\xA9nam", SongNotes::Title, 1 }, { "\xA9" "ART", SongNotes::Artist, 1 }, { "aART", SongNotes::AlbumArtist, 1 }, { "\xA9" "alb", SongNotes::Album, 1 },
    { "trkn", SongNotes::Track, 1 }, { "disk", SongNotes::Disc, 1 }, { "\xA9" "day", SongNotes::Date, 1 }, { "\xA9gen", SongNotes::Genre, 1 },
    { "gnre", SongNotes::Genre, 2 }, { "\xA9wrt", SongNotes::Composer, 1 }, { "\xA9" "cmt", SongNotes::Comment, 1 },
    // the words of Vorbis' comments, of APE tags and of what ID3 leaves to everybody
    { "TITLE", SongNotes::Title, 2 }, { "ARTIST", SongNotes::Artist, 2 }, { "ALBUMARTIST", SongNotes::AlbumArtist, 2 },
    { "ALBUM ARTIST", SongNotes::AlbumArtist, 3 }, { "ALBUM_ARTIST", SongNotes::AlbumArtist, 4 }, { "ALBUM", SongNotes::Album, 2 },
    { "TRACKNUMBER", SongNotes::Track, 2 }, { "TRACK", SongNotes::Track, 3 }, { "TRACKTOTAL", SongNotes::Tracks, 1 }, { "TOTALTRACKS", SongNotes::Tracks, 2 },
    { "DISCNUMBER", SongNotes::Disc, 2 }, { "DISC", SongNotes::Disc, 3 }, { "DISCTOTAL", SongNotes::Discs, 1 }, { "TOTALDISCS", SongNotes::Discs, 2 },
    { "DATE", SongNotes::Date, 4 }, { "YEAR", SongNotes::Date, 5 }, { "GENRE", SongNotes::Genre, 2 }, { "COMPOSER", SongNotes::Composer, 2 },
    { "COMMENT", SongNotes::Comment, 2 }, { "DESCRIPTION", SongNotes::Comment, 3 },
    // RIFF's chunks and AIFF's
    { "INAM", SongNotes::Title, 1 }, { "IART", SongNotes::Artist, 1 }, { "IPRD", SongNotes::Album, 1 }, { "IPRT", SongNotes::Track, 1 },
    { "ITRK", SongNotes::Track, 2 }, { "ICRD", SongNotes::Date, 1 }, { "IGNR", SongNotes::Genre, 1 }, { "ICMT", SongNotes::Comment, 1 },
    { "NAME", SongNotes::Title, 1 }, { "AUTH", SongNotes::Artist, 1 }, { "ANNO", SongNotes::Comment, 1 },
};

const Known *known(std::string_view name)
{
    const Known *const found = std::find_if(std::begin(kKnown), std::end(kKnown), [&](const Known &one) { return alike(one.name, name); });
    return found == std::end(kKnown) ? nullptr : found;
}

// The genres that ID3 has numbers for: 80 of its own, and those that Winamp put behind them.
constexpr const char *kGenres[] = {
    "Blues", "Classic Rock", "Country", "Dance", "Disco", "Funk", "Grunge", "Hip-Hop", "Jazz", "Metal", "New Age", "Oldies", "Other", "Pop", "R&B",
    "Rap", "Reggae", "Rock", "Techno", "Industrial", "Alternative", "Ska", "Death Metal", "Pranks", "Soundtrack", "Euro-Techno", "Ambient",
    "Trip-Hop", "Vocal", "Jazz+Funk", "Fusion", "Trance", "Classical", "Instrumental", "Acid", "House", "Game", "Sound Clip", "Gospel", "Noise",
    "Alternative Rock", "Bass", "Soul", "Punk", "Space", "Meditative", "Instrumental Pop", "Instrumental Rock", "Ethnic", "Gothic", "Darkwave",
    "Techno-Industrial", "Electronic", "Pop-Folk", "Eurodance", "Dream", "Southern Rock", "Comedy", "Cult", "Gangsta", "Top 40", "Christian Rap",
    "Pop/Funk", "Jungle", "Native American", "Cabaret", "New Wave", "Psychedelic", "Rave", "Showtunes", "Trailer", "Lo-Fi", "Tribal", "Acid Punk",
    "Acid Jazz", "Polka", "Retro", "Musical", "Rock & Roll", "Hard Rock", "Folk", "Folk-Rock", "National Folk", "Swing", "Fast Fusion", "Bebop",
    "Latin", "Revival", "Celtic", "Bluegrass", "Avantgarde", "Gothic Rock", "Progressive Rock", "Psychedelic Rock", "Symphonic Rock", "Slow Rock",
    "Big Band", "Chorus", "Easy Listening", "Acoustic", "Humour", "Speech", "Chanson", "Opera", "Chamber Music", "Sonata", "Symphony", "Booty Bass",
    "Primus", "Porn Groove", "Satire", "Slow Jam", "Club", "Tango", "Samba", "Folklore", "Ballad", "Power Ballad", "Rhythmic Soul", "Freestyle",
    "Duet", "Punk Rock", "Drum Solo", "A Cappella", "Euro-House", "Dance Hall", "Goa", "Drum & Bass", "Club-House", "Hardcore Techno", "Terror",
    "Indie", "BritPop", "Worldbeat", "Polsk Punk", "Beat", "Christian Gangsta Rap", "Heavy Metal", "Black Metal", "Crossover",
    "Contemporary Christian", "Christian Rock", "Merengue", "Salsa", "Thrash Metal", "Anime", "JPop", "Synthpop", "Abstract", "Art Rock", "Baroque",
    "Bhangra", "Big Beat", "Breakbeat", "Chillout", "Downtempo", "Dub", "EBM", "Eclectic", "Electro", "Electroclash", "Emo", "Experimental",
    "Garage", "Global", "IDM", "Illbient", "Industro-Goth", "Jam Band", "Krautrock", "Leftfield", "Lounge", "Math Rock", "New Romantic",
    "Nu-Breakz", "Post-Punk", "Post-Rock", "Psytrance", "Shoegaze", "Space Rock", "Trop Rock", "World Music", "Neoclassical", "Audiobook",
    "Audio Theatre", "Neue Deutsche Welle", "Podcast", "Indie Rock", "G-Funk", "Dubstep", "Garage Rock", "Psybient",
};
static_assert(std::size(kGenres) == 192);

// The number a text begins with, and how many letters it takes. -1: it begins with none, or with one that counts no song.
int numberOf(std::string_view text, size_t *letters = nullptr)
{
    int number = -1;
    const auto end = std::from_chars(text.data(), text.data() + text.size(), number);
    if (letters)
        *letters = size_t(end.ptr - text.data());
    return end.ec == std::errc() && number >= 0 && number < 100000 ? number : -1;
}

// ID3 writes a genre as its number, as a word, or both: "17", "(17)", "(4)Eurodisco". "((" begins a word with a bracket.
void addGenres(std::string_view text, std::vector<std::string> &genres)
{
    const auto add = [&genres](int number) {
        if (size_t(number) < std::size(kGenres))
            genres.emplace_back(kGenres[number]);
    };
    size_t letters = 0;
    if (const int number = numberOf(text, &letters); number >= 0 && letters == text.size())
        return add(number);
    while (text.size() > 2 && text[0] == '(') {
        const size_t end = text.find(')');
        const std::string_view inside = text.substr(1, end == std::string_view::npos ? 0 : end - 1);
        const int number = numberOf(inside, &letters);
        if (number >= 0 && letters == inside.size())
            add(number);
        else if (inside == "RX" || inside == "CR")
            genres.emplace_back(inside == "RX" ? "Remix" : "Cover");
        else
            break;
        text.remove_prefix(end + 1);
    }
    if (text.substr(0, 2) == "((")
        text.remove_prefix(1);
    if (!text.empty())
        genres.emplace_back(text);
}

// How many bytes the UTF-8 letter at `at` has. 0: there is no good one. `isCut`: the text ends inside it.
size_t letterAt(std::string_view text, size_t at, bool &isCut)
{
    const auto byte = [&text](size_t i) { return uint32_t(uint8_t(text[i])); };
    const uint32_t first = byte(at);
    if (first < 0x80)
        return 1;
    const size_t n = first >= 0xC2 && first < 0xE0 ? 2 : first >= 0xE0 && first < 0xF0 ? 3 : first >= 0xF0 && first < 0xF5 ? 4 : 0;
    uint32_t letter = first & (0x7Fu >> n);
    for (size_t i = 1; i < n; ++i) {
        if (at + i == text.size()) {
            isCut = true;
            return 0;
        }
        if ((byte(at + i) & 0xC0) != 0x80)
            return 0;
        letter = (letter << 6) | (byte(at + i) & 0x3F);
    }
    const bool isGood = n < 3 || (n == 3 ? letter >= 0x800 && (letter < 0xD800 || letter >= 0xE000) : letter >= 0x10000 && letter < 0x110000);
    return isGood ? n : 0;
}

} // namespace

std::string readable(std::string_view text)
{
    if (text.substr(0, 3) == "\xEF\xBB\xBF") // a mark that says it is UTF-8
        text.remove_prefix(3);
    bool isUtf8 = true, isCut = false, any = false;
    for (size_t at = 0; at < text.size();) {
        const size_t n = letterAt(text, at, isCut);
        if (n == 0) {
            isUtf8 = isCut && any; // a tag of version 1 may cut a word in the middle of a letter
            text = isUtf8 ? text.substr(0, at) : text;
            break;
        }
        any = any || n > 1;
        at += n;
    }
    std::string out;
    out.reserve(text.size());
    for (const char c : text) {
        static constexpr uint16_t kUpper[32] = { 0x20AC, 0, 0x201A, 0x192, 0x201E, 0x2026, 0x2020, 0x2021, 0x2C6, 0x2030, 0x160, 0x2039, 0x152, 0, 0x17D, 0,
                                                 0, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014, 0x2DC, 0x2122, 0x161, 0x203A, 0x153, 0, 0x17E, 0x178 };
        const auto byte = uint8_t(c);
        if (byte == 0x7F || (byte < 0x20 && c != '\t' && c != '\n' && c != '\r'))
            continue;
        if (byte < 0x80 || isUtf8)
            out += c;
        else if (const uint32_t letter = byte < 0xA0 ? kUpper[byte - 0x80] : byte)
            addLetter(out, letter);
    }
    static constexpr char kSpace[] = " \t\r\n";
    const size_t begin = out.find_first_not_of(kSpace);
    return begin == std::string::npos ? std::string() : out.substr(begin, out.find_last_not_of(kSpace) + 1 - begin);
}

void SongNotes::begin(TagKind kind)
{
    kind_ = kind;
    isNew_ = true;
}

bool SongNotes::wants(std::string_view name, uint64_t letters) const
{
    if (letters > kMostText)
        return false;
    return kind_ == TagKind::Comments ? name.empty() : (kind_ == TagKind::Id3 && (name == "TXXX" || name == "TXX")) || known(name);
}

void SongNotes::note(std::string_view name, std::string_view text)
{
    const Known *const is = known(name);
    if (!is || text.size() > 2 * kMostText)
        return;
    std::vector<std::string> texts;
    for (size_t at = 0; at <= text.size() && texts.size() < kMostTexts;) {
        const size_t end = std::min(text.find('\0', at), text.size());
        std::string one = readable(text.substr(at, end - at));
        const bool isNumbered = kind_ == TagKind::Id3 || kind_ == TagKind::Id3Last || is->name == "gnre";
        if (is->field == Genre && isNumbered && !one.empty())
            addGenres(one, texts);
        else if (!one.empty() && one.size() <= kMostText)
            texts.push_back(std::move(one));
        at = end + 1;
    }
    if (texts.empty())
        return;
    if (isNew_ && tags_.size() == kMostTags)
        return;
    if (std::exchange(isNew_, false))
        tags_.push_back({ kind_, {} });
    Said &said = tags_.back().said[is->field];
    if (said.order && said.order < is->order)
        return;
    if (said.order > is->order)
        said.texts.clear();
    said.order = is->order;
    for (std::string &one : texts) {
        if (said.texts.size() < kMostTexts && one.size() <= room_ && std::find(said.texts.begin(), said.texts.end(), one) == said.texts.end()) {
            room_ -= one.size();
            said.texts.push_back(std::move(one));
        }
    }
}

void SongNotes::picture(const TagPicture &picture)
{
    const int rank = picture.shows == 3 ? 3 : picture.shows == 0 ? 2 : picture.shows <= 2 ? 0 : 1;
    if (rank <= rank_)
        return;
    const PictureHead head = pictureHead(picture.look, picture.at, picture.size);
    if (head.kind == PictureKind::None)
        return;
    Cover found { head, picture.size, rank == 3, {} };
    if (wantsBytes_) {
        const uint8_t *const p = picture.look(picture.at, size_t(picture.size));
        if (!p)
            return;
        found.bytes.assign(p, p + size_t(picture.size));
    }
    cover = std::move(found);
    rank_ = rank;
}

SongTexts SongNotes::found(CodecId codec) const
{
    // The format's own kind first. Of an MP3 that is ID3, and an APE tag comes behind it.
    const bool isApe = codec == CodecId::Ape || codec == CodecId::WavPack;
    const auto rankOf = [isApe](const Tag *tag) {
        switch (tag->kind) {
        case TagKind::Comments:
        case TagKind::Items: return 0;
        case TagKind::Ape: return isApe ? 0 : 2;
        case TagKind::Id3: return 1;
        case TagKind::Chunks: return 3;
        case TagKind::Id3Last: break; // the last resort: 30 letters, and nobody knows in which coding
        }
        return 4;
    };
    std::vector<const Tag *> tags;
    for (const Tag &tag : tags_)
        tags.push_back(&tag);
    std::stable_sort(tags.begin(), tags.end(), [&](const Tag *one, const Tag *other) { return rankOf(one) < rankOf(other); });
    const auto tagWith = [&tags](Field field) {
        const auto at = std::find_if(tags.begin(), tags.end(), [field](const Tag *tag) { return !tag->said[field].texts.empty(); });
        return at == tags.end() ? nullptr : *at;
    };
    const auto all = [&](Field field) {
        const Tag *const tag = tagWith(field);
        return tag ? tag->said[field].texts : std::vector<std::string>();
    };
    const auto first = [&](Field field) {
        const Tag *const tag = tagWith(field);
        return tag ? tag->said[field].texts.front() : std::string();
    };
    // "3/12", or two notes.
    const auto place = [&](Field field, Field ofHowMany, int &number, int &many) {
        const std::string text = first(field);
        number = numberOf(text);
        if (const size_t sign = text.find('/'); sign != std::string::npos)
            many = numberOf(std::string_view(text).substr(sign + 1));
        if (many <= 0)
            many = numberOf(first(ofHowMany));
        if (many == 0)
            many = -1;
    };
    SongTexts found;
    found.title = first(Title), found.album = first(Album), found.comment = first(Comment), found.date = first(Date);
    found.artists = all(Artist), found.albumArtists = all(AlbumArtist), found.genres = all(Genre), found.composers = all(Composer);
    place(Track, Tracks, found.track, found.tracks);
    place(Disc, Discs, found.disc, found.discs);
    const auto isDigit = [](char c) { return c >= '0' && c <= '9'; };
    const auto areDigits = [&](std::string_view text) { return text.size() == 4 && std::all_of(text.begin(), text.end(), isDigit); };
    // Up to version 3 ID3 has the day in a note of its own, as DDMM.
    if (const Tag *const tag = tagWith(Date); tag && areDigits(found.date) && !tag->said[DayAndMonth].texts.empty())
        if (const std::string &day = tag->said[DayAndMonth].texts.front(); areDigits(day))
            found.date += "-" + day.substr(2) + "-" + day.substr(0, 2);
    for (size_t at = 0; at + 4 <= found.date.size() && found.year < 0; ++at)
        if ((at == 0 || !isDigit(found.date[at - 1])) && areDigits(std::string_view(found.date).substr(at, 4)) && found.date[at] != '0')
            found.year = numberOf(std::string_view(found.date).substr(at, 4));
    return found;
}

} // namespace srpss_audio
