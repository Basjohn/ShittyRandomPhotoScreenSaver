#include "song_notes.h"

#include <algorithm>
#include <charconv>
#include <iterator>

namespace srpss_audio {

namespace {

constexpr size_t kMostText = 65536; // bytes of one
constexpr size_t kMostTexts = 100;  // of one kind in one tag
constexpr size_t kMostTags = 16;

// Every name under which a tag says something we want, in any case. The names of all kinds of tags stand together, but those of
// chunks count in chunks only: elsewhere everybody may call a note NAME. A lower order is the better one, where a tag says the
// same twice. One that ends in a colon stands for every name that begins with it: somebody's own, as RATING:me@home.
constexpr struct Known {
    std::string_view name;
    SongNotes::Field field;
    int order;
    bool isChunk = false;
} kKnown[] = {
    // ID3's frames, first as version 2 calls them
    { "TT2", SongNotes::Title, 1 }, { "TIT2", SongNotes::Title, 1 }, { "TP1", SongNotes::Artist, 1 }, { "TPE1", SongNotes::Artist, 1 },
    { "TP2", SongNotes::AlbumArtist, 1 }, { "TPE2", SongNotes::AlbumArtist, 1 }, { "TAL", SongNotes::Album, 1 }, { "TALB", SongNotes::Album, 1 },
    { "TRK", SongNotes::Track, 1 }, { "TRCK", SongNotes::Track, 1 }, { "TPA", SongNotes::Disc, 1 }, { "TPOS", SongNotes::Disc, 1 },
    { "TDRC", SongNotes::Date, 1 }, { "TYE", SongNotes::Date, 2 }, { "TYER", SongNotes::Date, 2 }, { "TDRL", SongNotes::Date, 3 },
    { "TDA", SongNotes::DayAndMonth, 1 }, { "TDAT", SongNotes::DayAndMonth, 1 }, { "TCO", SongNotes::Genre, 1 }, { "TCON", SongNotes::Genre, 1 },
    { "TST", SongNotes::TitleSort, 1 }, { "TSOT", SongNotes::TitleSort, 1 }, { "TSP", SongNotes::ArtistSort, 1 }, { "TSOP", SongNotes::ArtistSort, 1 },
    { "TSA", SongNotes::AlbumSort, 1 }, { "TSOA", SongNotes::AlbumSort, 1 }, { "TS2", SongNotes::AlbumArtistSort, 1 }, { "TSO2", SongNotes::AlbumArtistSort, 1 },
    { "TSC", SongNotes::ComposerSort, 1 }, { "TSOC", SongNotes::ComposerSort, 1 }, { "TCP", SongNotes::Compilation, 1 }, { "TCMP", SongNotes::Compilation, 1 },
    { "TDOR", SongNotes::Original, 1 }, { "TOR", SongNotes::Original, 2 }, { "TORY", SongNotes::Original, 2 },
    { "TCM", SongNotes::Composer, 1 }, { "TCOM", SongNotes::Composer, 1 }, { "COM", SongNotes::Comment, 1 }, { "COMM", SongNotes::Comment, 1 },
    // MP4's items
    { "\xA9nam", SongNotes::Title, 1 }, { "\xA9" "ART", SongNotes::Artist, 1 }, { "aART", SongNotes::AlbumArtist, 1 }, { "\xA9" "alb", SongNotes::Album, 1 },
    { "trkn", SongNotes::Track, 1 }, { "disk", SongNotes::Disc, 1 }, { "\xA9" "day", SongNotes::Date, 1 }, { "\xA9gen", SongNotes::Genre, 1 },
    { "gnre", SongNotes::Genre, 2 }, { "\xA9wrt", SongNotes::Composer, 1 }, { "\xA9" "cmt", SongNotes::Comment, 1 },
    { "sonm", SongNotes::TitleSort, 1 }, { "soar", SongNotes::ArtistSort, 1 }, { "soal", SongNotes::AlbumSort, 1 }, { "soaa", SongNotes::AlbumArtistSort, 1 },
    { "soco", SongNotes::ComposerSort, 1 }, { "cpil", SongNotes::Compilation, 1 },
    // the words of Vorbis' comments, of APE tags and of what ID3 leaves to everybody
    { "TITLE", SongNotes::Title, 2 }, { "ARTIST", SongNotes::Artist, 2 }, { "ALBUMARTIST", SongNotes::AlbumArtist, 2 },
    { "ALBUM ARTIST", SongNotes::AlbumArtist, 3 }, { "ALBUM_ARTIST", SongNotes::AlbumArtist, 4 }, { "ALBUM", SongNotes::Album, 2 },
    { "TRACKNUMBER", SongNotes::Track, 2 }, { "TRACK", SongNotes::Track, 3 }, { "TRACKTOTAL", SongNotes::Tracks, 1 }, { "TOTALTRACKS", SongNotes::Tracks, 2 },
    { "DISCNUMBER", SongNotes::Disc, 2 }, { "DISC", SongNotes::Disc, 3 }, { "DISCTOTAL", SongNotes::Discs, 1 }, { "TOTALDISCS", SongNotes::Discs, 2 },
    { "DATE", SongNotes::Date, 4 }, { "YEAR", SongNotes::Date, 5 }, { "GENRE", SongNotes::Genre, 2 }, { "COMPOSER", SongNotes::Composer, 2 },
    { "COMMENT", SongNotes::Comment, 2 }, { "DESCRIPTION", SongNotes::Comment, 3 },
    { "ARTISTS", SongNotes::Artists, 1 }, { "ALBUMARTISTS", SongNotes::AlbumArtists, 1 }, { "ALBUM ARTISTS", SongNotes::AlbumArtists, 2 },
    { "TITLESORT", SongNotes::TitleSort, 2 }, { "ARTISTSORT", SongNotes::ArtistSort, 2 }, { "ALBUMSORT", SongNotes::AlbumSort, 2 },
    { "ALBUMARTISTSORT", SongNotes::AlbumArtistSort, 2 }, { "COMPOSERSORT", SongNotes::ComposerSort, 2 }, { "COMPILATION", SongNotes::Compilation, 2 },
    { "ORIGINALDATE", SongNotes::Original, 3 }, { "ORIGINALYEAR", SongNotes::Original, 4 },
    // what hangs on a song beside its names: first ID3's own, then MP4's, then everybody's
    { "TMOO", SongNotes::Mood, 1 }, { "POPM", SongNotes::Rating, 2 }, { "POP", SongNotes::Rating, 2 }, { "UFID", SongNotes::RecordingId, 1 },
    { "UFI", SongNotes::RecordingId, 1 }, { "USLT", SongNotes::Lyrics, 1 }, { "ULT", SongNotes::Lyrics, 1 }, { "SYLT", SongNotes::Lyrics, 1 },
    { "SLT", SongNotes::Lyrics, 1 }, { "rate", SongNotes::Rating, 2 }, { "\xA9lyr", SongNotes::Lyrics, 1 },
    { "MOOD", SongNotes::Mood, 2 }, { "FMPS_RATING", SongNotes::Rating, 1 }, { "RATING", SongNotes::Rating, 3 }, { "RATING:", SongNotes::Rating, 4 }, { "LYRICS", SongNotes::Lyrics, 2 },
    { "UNSYNCEDLYRICS", SongNotes::Lyrics, 2 }, { "UNSYNCED LYRICS", SongNotes::Lyrics, 2 }, { "SYNCEDLYRICS", SongNotes::Lyrics, 2 },
    { "MUSICBRAINZ_TRACKID", SongNotes::RecordingId, 2 }, { "MusicBrainz Track Id", SongNotes::RecordingId, 2 },
    { "MUSICBRAINZ_RELEASETRACKID", SongNotes::ReleaseTrackId, 1 }, { "MusicBrainz Release Track Id", SongNotes::ReleaseTrackId, 1 },
    { "MUSICBRAINZ_ALBUMID", SongNotes::ReleaseId, 1 }, { "MusicBrainz Album Id", SongNotes::ReleaseId, 1 },
    { "MUSICBRAINZ_RELEASEGROUPID", SongNotes::ReleaseGroupId, 1 }, { "MusicBrainz Release Group Id", SongNotes::ReleaseGroupId, 1 },
    { "MUSICBRAINZ_ARTISTID", SongNotes::ArtistIds, 1 }, { "MusicBrainz Artist Id", SongNotes::ArtistIds, 1 },
    { "MUSICBRAINZ_ALBUMARTISTID", SongNotes::AlbumArtistIds, 1 }, { "MusicBrainz Album Artist Id", SongNotes::AlbumArtistIds, 1 },
    // RIFF's chunks and AIFF's
    { "INAM", SongNotes::Title, 1, true }, { "IART", SongNotes::Artist, 1, true }, { "IPRD", SongNotes::Album, 1, true },
    { "IPRT", SongNotes::Track, 1, true }, { "ITRK", SongNotes::Track, 2, true }, { "ICRD", SongNotes::Date, 1, true },
    { "IGNR", SongNotes::Genre, 1, true }, { "ICMT", SongNotes::Comment, 1, true }, { "NAME", SongNotes::Title, 1, true },
    { "AUTH", SongNotes::Artist, 1, true }, { "ANNO", SongNotes::Comment, 1, true },
};

const Known *known(std::string_view name, TagKind in)
{
    const auto isIt = [&](const Known &one) {
        const std::string_view wanted = one.name.back() == ':' ? name.substr(0, one.name.size()) : name;
        return (!one.isChunk || in == TagKind::Chunks) && alike(one.name, wanted);
    };
    const Known *const found = std::find_if(std::begin(kKnown), std::end(kKnown), isIt);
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

std::string_view trimmed(std::string_view text)
{
    const size_t begin = text.find_first_not_of(' ');
    return begin == std::string_view::npos ? std::string_view() : text.substr(begin, text.find_last_not_of(' ') + 1 - begin);
}

// Taggers of ID3 up to version 3 write "/" between names, and it stands in names as well. The credit knows: "One/Two" of "One feat.
// Two" are two, and the "AC/DC" that is credited is one. Nothing: the credit does not have them all.
std::vector<std::string> partedByCredit(std::string_view text, std::string_view credit)
{
    std::vector<std::string> names;
    if (text.find('/') == std::string_view::npos || std::max(text.size(), credit.size()) > 512 || credit.find(text) != std::string_view::npos)
        return names;
    for (size_t at = 0; at < text.size();) { // each time the longest piece that is credited
        size_t end = text.size();
        while (end > at && credit.find(trimmed(text.substr(at, end - at))) == std::string_view::npos) {
            const size_t sign = text.rfind('/', end - 1);
            end = sign == std::string_view::npos || sign <= at ? at : sign;
        }
        if (end == at)
            return {};
        names.emplace_back(trimmed(text.substr(at, end - at)));
        at = end + 1;
    }
    return names;
}

// The single names in what a tag says. Between names taggers write ";". A comma and "/" stand in names.
std::vector<std::string> namesOf(const std::vector<std::string> &texts, std::string_view credit = {})
{
    std::vector<std::string> names;
    const auto add = [&names](std::string_view name) {
        if (!name.empty() && names.size() < kMostTexts && std::find(names.begin(), names.end(), name) == names.end())
            names.emplace_back(name);
    };
    for (const std::string &text : texts) {
        for (size_t at = 0; at <= text.size() && names.size() < kMostTexts;) {
            const size_t end = std::min(text.find(';', at), text.size());
            const std::string_view one = trimmed(std::string_view(text).substr(at, end - at));
            if (const std::vector<std::string> parts = partedByCredit(one, credit); parts.empty())
                add(one);
            else
                std::for_each(parts.begin(), parts.end(), add);
            at = end + 1;
        }
    }
    return names;
}

// MusicBrainz' numbers among what was written: 32 digits to the base of 16 in five groups. Whatever stands between them
// parts them, and what is no such number is not handed on.
std::vector<std::string> numbersOf(const std::vector<std::string> &texts)
{
    constexpr size_t kLetters = 36;
    std::vector<std::string> numbers;
    const auto isOne = [](std::string_view text) {
        for (size_t i = 0; i < kLetters; ++i) {
            const char c = text[i];
            const bool isSign = i == 8 || i == 13 || i == 18 || i == 23;
            if (isSign ? c != '-' : !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')))
                return false;
        }
        return true;
    };
    for (const std::string &text : texts)
        for (size_t at = 0; at + kLetters <= text.size() && numbers.size() < kMostTexts;) {
            std::string one = text.substr(at, kLetters);
            if (!isOne(one)) {
                ++at;
                continue;
            }
            std::transform(one.begin(), one.end(), one.begin(), [](char c) { return c >= 'A' && c <= 'F' ? char(c - 'A' + 'a') : c; });
            if (std::find(numbers.begin(), numbers.end(), one) == numbers.end())
                numbers.push_back(std::move(one));
            at += kLetters;
        }
    return numbers;
}

// How much somebody likes the song, from 1 to 100, in words. Empty: nobody says. ID3 has a name, a zero and a byte, of which
// each star has a stretch, as Windows reads it. Picard gives each star the same share of it, under its own name or its user's,
// and MusicBee and MediaMonkey have bytes of their own for half stars. Elsewhere a number with a point and up to 1 is a share of
// all there is, as FMPS and Picard write it; others write stars up to 5, perhaps with halves, or go up to 100.
std::string ratingOf(std::string_view name, std::string_view text)
{
    static constexpr struct {
        int byte, rating;
    } kBytes[] = { { 13, 10 }, { 51, 20 }, { 54, 30 }, { 102, 40 }, { 118, 50 }, { 186, 70 }, { 242, 90 } };
    int rating = 0;
    if (alike(name, "POPM") || alike(name, "POP")) {
        const size_t zero = text.find('\0');
        const int byte = zero == std::string_view::npos || zero + 1 >= text.size() ? 0 : uint8_t(text[zero + 1]);
        if (text.substr(0, zero) == "users@musicbrainz.org")
            rating = (byte * 100 + 127) / 255;
        else
            for (const auto &[is, means] : kBytes)
                rating = is == byte ? means : rating;
        if (rating == 0)
            rating = byte == 0 ? 0 : byte < 32 ? 20 : byte < 96 ? 40 : byte < 160 ? 60 : byte < 224 ? 80 : 100;
    } else {
        const bool isFmps = alike(name, "FMPS_RATING");
        double number = 0.0;
        if (std::from_chars(text.data(), text.data() + text.size(), number).ec != std::errc() || !(number > 0.0 && number <= (isFmps ? 1.0 : 100.0)))
            return {};
        const bool isShare = isFmps || (number <= 1.0 && text.find('.') != std::string_view::npos);
        rating = std::max(1, int((isShare ? number * 100.0 : number <= 5.0 ? number * 20.0 : number) + 0.5));
    }
    return rating > 0 ? std::to_string(rating) : std::string();
}

std::string joined(const std::vector<std::string> &names)
{
    std::string all;
    for (const std::string &name : names)
        all += (all.empty() ? "" : ", ") + name;
    return all;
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
    return kind_ == TagKind::Comments ? name.empty() : (kind_ == TagKind::Id3 && (name == "TXXX" || name == "TXX")) || known(name, kind_);
}

void SongNotes::note(std::string_view name, std::string_view text)
{
    const Known *const is = known(name, kind_);
    if (!is || text.size() > 2 * kMostText)
        return;
    std::string plain; // what is kept of it where that is no text
    if (is->field == Rating)
        text = plain = ratingOf(name, text);
    else if (is->field == Lyrics)
        text = text.empty() ? "" : "1"; // that there are words, and not the words
    else if (is->name == "UFID" || is->name == "UFI") // who gave the number, a zero, the number
        text = text.substr(0, 23) == std::string_view("http://musicbrainz.org\0", 23) ? text.substr(23) : std::string_view();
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
    found.originalDate = first(Original), found.titleSort = first(TitleSort), found.artistSort = first(ArtistSort), found.albumSort = first(AlbumSort);
    found.albumArtistSort = first(AlbumArtistSort), found.composerSort = first(ComposerSort);
    found.genres = namesOf(all(Genre)), found.composers = namesOf(all(Composer));
    // How somebody is credited, and beside it the single names, if the same tag has them.
    const auto people = [&](Field credited, Field single, std::string &credit, std::vector<std::string> &names) {
        const Tag *const tag = tagWith(credited);
        credit = tag ? joined(tag->said[credited].texts) : std::string();
        const std::vector<std::string> list = tag ? tag->said[single].texts : all(single);
        names = list.empty() ? namesOf(all(credited)) : namesOf(list, credit);
        if (credit.empty())
            credit = joined(names);
    };
    people(Artist, Artists, found.artist, found.artists);
    people(AlbumArtist, AlbumArtists, found.albumArtist, found.albumArtists);
    const std::string compiled = first(Compilation);
    found.isCompilation = numberOf(compiled) > 0 || alike(compiled, "TRUE");
    found.moods = namesOf(all(Mood));
    found.hasLyrics = !first(Lyrics).empty();
    found.rating = numberOf(first(Rating));
    const auto firstNumber = [&](Field field) {
        const std::vector<std::string> numbers = numbersOf(all(field));
        return numbers.empty() ? std::string() : numbers.front();
    };
    found.recordingId = firstNumber(RecordingId), found.releaseTrackId = firstNumber(ReleaseTrackId);
    found.releaseId = firstNumber(ReleaseId), found.releaseGroupId = firstNumber(ReleaseGroupId);
    found.artistIds = numbersOf(all(ArtistIds)), found.albumArtistIds = numbersOf(all(AlbumArtistIds));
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
