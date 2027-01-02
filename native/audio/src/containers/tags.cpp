#include "tags.h"

#include <algorithm>
#include <charconv>
#include <cstring>
#include <string>
#include <vector>

#include "../base/bytes.h"

namespace srpss_audio {

namespace {

constexpr double kUsualLoudness = 89.0;  // dB, as ReplayGain first called it: -18 LUFS
constexpr double kUsualUnits = -18.0;    // LUFS
constexpr double kOpusUnits = -23.0;     // what R128_* count from (RFC 7845, 5.2.1)
constexpr size_t kMostText = 512;        // no note we want is longer
constexpr uint64_t kMostTag = 16u << 20; // of a tag that can only be read whole, beside a picture in it
constexpr size_t kMostWords = 1024;      // in front of a picture, about it

using Source = Loudness::Source;

// The number a text begins with. `rest`: what stands behind it.
bool numberOf(std::string_view text, double &number, std::string_view *rest = nullptr)
{
    std::string plain(text.substr(0, 40));
    std::replace(plain.begin(), plain.end(), ',', '.');
    size_t at = plain.find_first_not_of(" \t");
    if (at != std::string::npos && plain[at] == '+')
        ++at;
    if (at == std::string::npos)
        return false;
    const auto end = std::from_chars(plain.data() + at, plain.data() + plain.size(), number);
    if (end.ec != std::errc() || !std::isfinite(number))
        return false;
    if (rest)
        *rest = text.substr(size_t(end.ptr - plain.data()));
    return true;
}

uint32_t safe32(const uint8_t *p) // four times seven bits
{
    return (uint32_t(p[0] & 0x7F) << 21) | (uint32_t(p[1] & 0x7F) << 14) | (uint32_t(p[2] & 0x7F) << 7) | uint32_t(p[3] & 0x7F);
}

// ID3 may put a zero behind every FF, so that nobody takes the tag for sound.
std::vector<uint8_t> withoutGuards(const uint8_t *p, size_t n)
{
    std::vector<uint8_t> plain;
    plain.reserve(n);
    for (size_t i = 0; i < n; ++i) {
        plain.push_back(p[i]);
        if (p[i] == 0xFF && i + 1 < n && p[i + 1] == 0)
            ++i;
    }
    return plain;
}

// The texts of an ID3 frame from `at` on, each up to its zero.
class Texts {
public:
    // Letters of one byte (0) come as they are, UTF-8 (3) mended, and those of 16 bits (1 with a mark in front, 2) as UTF-8.
    Texts(const std::vector<uint8_t> &frame, size_t at, uint8_t coding)
        : frame_(frame), at_(at), wide_(coding == 1 || coding == 2), isUtf8_(coding == 3), big_(coding == 2) { }

    bool more() const { return at_ < frame_.size(); }
    size_t at() const { return at_; } // behind the zero
    std::string next()
    {
        if (!more())
            return {};
        size_t n = frame_.size() - at_;
        if (wide_) {
            std::string text = narrowed(frame_.data() + at_, n, big_);
            at_ += n;
            return text;
        }
        const auto from = frame_.begin() + ptrdiff_t(at_), to = std::find(from, frame_.end(), uint8_t(0));
        at_ += size_t(to - from) + 1;
        const std::string text(from, to);
        return isUtf8_ ? mended(text) : text;
    }

private:
    const std::vector<uint8_t> &frame_;
    size_t at_;
    const bool wide_, isUtf8_;
    bool big_;
};

// "Relative volume adjustment": a name, then for each channel a kind, a gain in 1/512 dB and a highest sample of so many bits.
void readVolume(std::string_view text, Loudness &said)
{
    const std::vector<uint8_t> frame(text.begin(), text.end());
    Texts texts(frame, 0, 0);
    const std::string name = texts.next();
    size_t at = texts.at();
    Loudness::Level *const level = alike(name, "track") ? &said.track : alike(name, "album") ? &said.album : nullptr;
    while (level && at + 4 <= frame.size()) {
        const uint8_t channel = frame[at], bits = frame[at + 3];
        const double gain = double(int16_t(be16(&frame[at + 1]))) / 512.0;
        const size_t bytes = (size_t(bits) + 7) / 8;
        at += 4;
        if (channel == 1) { // all of them together
            level->note(Source::Volume, gain);
            double peak = 0.0;
            for (size_t i = 0; i < bytes && at + i < frame.size(); ++i)
                peak = peak * 256.0 + frame[at + i];
            if (bits > 1 && at + bytes <= frame.size())
                level->notePeak(peak / std::ldexp(1.0, bits - 1));
        }
        at += bytes;
    }
}

// A frame of texts: how they are written, in a comment also its language, in COMM and TXXX what the note is called, and then
// what it says, which may be several texts.
void readTextFrame(const std::string &name, const std::vector<uint8_t> &frame, const TagListeners &who)
{
    const bool isComment = name == "COMM" || name == "COM";
    Texts texts(frame, isComment ? 4 : 1, frame[0]);
    std::string called = isComment || name == "TXXX" || name == "TXX" ? texts.next() : name;
    if (isComment && called.empty())
        called = name;
    std::string text = texts.next();
    while (texts.more())
        text += '\0', text += texts.next();
    who.note(called, text);
}

// Frames of ID3 that are no list of texts. What is handed on stands in front of each.
bool readOddFrame(const std::string &name, const std::vector<uint8_t> &frame, const TagListeners &who)
{
    const std::string_view all(reinterpret_cast<const char *>(frame.data()), frame.size());
    if (name == "RVA2" || name == "UFID" || name == "UFI" || name == "POPM" || name == "POP") {
        who.note(name, all); // a volume, a number somebody gave the song, a rating: as they are
    } else if (name == "USLT" || name == "ULT" || name == "SYLT" || name == "SLT") { // that there are words, and not the words
        Texts texts(frame, 4, frame[0]);
        if (name[0] == 'U')
            texts.next(); // what they are called
        if (name[0] == 'U' ? !texts.next().empty() : frame.size() > 8)
            who.note(name, "1");
    } else {
        return false;
    }
    return true;
}

// The picture that begins at `at` of what `look` shows, behind some words about it.
void bring(const Look &look, uint64_t at, uint64_t end, uint32_t shows, const TagListeners &who)
{
    if (at < end)
        who.picture({ look, at, end - at, shows });
}

// The first bytes of [at, end), in which the words about a picture have room.
std::vector<uint8_t> wordsOf(const Look &look, uint64_t at, uint64_t end)
{
    const auto n = size_t(std::min<uint64_t>(end - std::min(at, end), kMostWords));
    const uint8_t *const p = n ? look(at, n) : nullptr;
    return p ? std::vector<uint8_t>(p, p + n) : std::vector<uint8_t>();
}

// ID3's frame for a picture: how its words are written, what kind of file it is (in version 2 with three letters), what it
// shows, a word about it, and the picture. "-->": only where it could be found.
void readPictureFrame(const Look &look, uint64_t at, uint64_t end, bool isShort, const TagListeners &who)
{
    const std::vector<uint8_t> words = wordsOf(look, at, end);
    if (words.size() < 6)
        return;
    Texts kind(words, 1, 0);
    const std::string is = isShort ? std::string(words.begin() + 1, words.begin() + 4) : kind.next();
    const size_t behind = isShort ? 4 : kind.at();
    if (is == "-->" || behind + 1 >= words.size())
        return;
    Texts about(words, behind + 1, words[0]);
    about.next();
    if (about.at() < words.size())
        bring(look, at + about.at(), end, words[behind], who);
}

// An APE tag's picture: a name for the file, a zero, the picture. What it shows stands in the item's own name.
void readApePicture(const Look &look, uint64_t at, uint64_t end, std::string_view name, const TagListeners &who)
{
    const std::vector<uint8_t> words = wordsOf(look, at, end);
    const auto zero = std::find(words.begin(), words.end(), uint8_t(0));
    if (zero != words.end())
        bring(look, at + uint64_t(zero - words.begin()) + 1, end, alike(name, "Cover Art (Front)") ? 3 : alike(name, "Cover Art (Icon)") ? 1 : 8, who);
}

// Bytes that were written in letters (base64), four letters for three of them. Of a letter that stands for nothing on there is no more.
Look unlettered(const Look &look, uint64_t at, uint64_t letters, std::vector<uint8_t> &bytes)
{
    return [&look, &bytes, at, letters](uint64_t where, size_t n) -> const uint8_t * {
        const uint64_t from = where / 3 * 4, to = std::min((where + n + 2) / 3 * 4, letters);
        const uint8_t *const p = n > 0 && where + n <= letters / 4 * 3 + (letters % 4) * 3 / 4 ? look(at + from, size_t(to - from)) : nullptr;
        if (!p)
            return nullptr;
        bytes.clear();
        bytes.reserve(size_t(to - from) / 4 * 3 + 3);
        uint32_t four = 0;
        for (size_t i = 0; i < size_t(to - from + 3) / 4 * 4; ++i) {
            const uint8_t c = i < to - from ? p[i] : uint8_t('=');
            const int value = c >= 'A' && c <= 'Z' ? c - 'A' : c >= 'a' && c <= 'z' ? c - 'a' + 26 : c >= '0' && c <= '9' ? c - '0' + 52
                : c == '+' ? 62 : c == '/' ? 63 : c == '=' ? 0 : -1;
            if (value < 0)
                return nullptr;
            four = (four << 6) | uint32_t(value);
            if (i % 4 == 3)
                bytes.insert(bytes.end(), { uint8_t(four >> 16), uint8_t(four >> 8), uint8_t(four) });
        }
        return bytes.data() + where % 3;
    };
}

} // namespace

bool alike(std::string_view one, std::string_view other)
{
    const auto lower = [](char c) { return c >= 'A' && c <= 'Z' ? char(c - 'A' + 'a') : c; };
    return std::equal(one.begin(), one.end(), other.begin(), other.end(), [&](char a, char b) { return lower(a) == lower(b); });
}

void addLetter(std::string &text, uint32_t letter)
{
    static constexpr uint32_t kFirst[] = { 0, 0xC0, 0xE0, 0xF0 };
    const int more = letter < 0x80 ? 0 : letter < 0x800 ? 1 : letter < 0x10000 ? 2 : 3;
    text += char(kFirst[more] | (letter >> (6 * more)));
    for (int i = more - 1; i >= 0; --i)
        text += char(0x80 | ((letter >> (6 * i)) & 0x3F));
}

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

std::string mended(std::string_view text)
{
    std::string out;
    for (size_t at = 0; at < text.size();) {
        bool isCut = false;
        if (const size_t n = letterAt(text, at, isCut)) {
            out += text.substr(at, n);
            at += n;
            continue;
        }
        addLetter(out, 0xFFFD);
        while (++at < text.size() && (uint8_t(text[at]) & 0xC0) == 0x80) // the rest of what is no letter
            continue;
    }
    return out;
}

std::string narrowed(const uint8_t *p, size_t &n, bool &big)
{
    std::string text;
    const auto unitAt = [&](size_t at) { return uint32_t(big ? be16(p + at) : le16(p + at)); };
    size_t at = 0;
    for (; at + 1 < n; at += 2) {
        uint32_t letter = unitAt(at);
        if (letter == 0)
            break;
        if (letter == 0xFFFE)
            big = !big;
        if (letter == 0xFFFE || letter == 0xFEFF)
            continue;
        if (letter >= 0xD800 && letter < 0xE000) { // one of two that belong together
            const uint32_t other = letter < 0xDC00 && at + 3 < n ? unitAt(at + 2) : 0;
            const bool isPair = other >= 0xDC00 && other < 0xE000;
            letter = isPair ? 0x10000 + ((letter - 0xD800) << 10) + (other - 0xDC00) : 0xFFFD;
            at += isPair ? 2 : 0;
        }
        addLetter(text, letter);
    }
    n = std::min(n, at + 2);
    return text;
}

bool LoudnessNotes::wants(std::string_view name, uint64_t letters) const
{
    if (letters > kMostText)
        return false;
    switch (kind_) {
    case TagKind::Id3: return name == "TXXX" || name == "TXX" || name == "COMM" || name == "COM" || name == "RVA2";
    case TagKind::Items: return name == "----";
    case TagKind::Ape:
    case TagKind::Comments: return true;
    case TagKind::Id3Last:
    case TagKind::Chunks: break; // these know nothing of loudness
    }
    return false;
}

void LoudnessNotes::note(std::string_view name, std::string_view text)
{
    if (kind_ == TagKind::Id3 && name == "RVA2")
        return readVolume(text, said);
    if (kind_ == TagKind::Id3 || kind_ == TagKind::Items) // of several texts the first one counts, with its own unit
        text = text.substr(0, text.find('\0'));
    double number = 0.0;
    std::string_view unit;
    if (alike(name, "ITUNNORM")) {
        // Ten numbers in hexadecimal: how far off the left and the right channel are, in two ways, and at the seventh and the
        // eighth place their highest samples.
        uint32_t numbers[8] = {};
        const char *at = text.data(), *const end = text.data() + text.size();
        for (uint32_t &one : numbers) {
            while (at < end && *at == ' ')
                ++at;
            const auto found = std::from_chars(at, end, one, 16);
            if (found.ec != std::errc())
                return;
            at = found.ptr;
        }
        if (const uint32_t most = std::max(numbers[0], numbers[1]); most > 0)
            said.track.note(Source::SoundCheck, -10.0 * std::log10(double(most) / 1000.0));
        said.track.notePeak(double(std::max(numbers[6], numbers[7])) / 32768.0);
        return;
    }
    if (name.size() < 14 || !numberOf(text, number, &unit))
        return;
    if (alike(name, "REPLAYGAIN_TRACK_GAIN"))
        named_.track.note(Source::ReplayGain, number);
    else if (alike(name, "REPLAYGAIN_ALBUM_GAIN"))
        named_.album.note(Source::ReplayGain, number);
    else if (alike(name, "REPLAYGAIN_TRACK_PEAK"))
        named_.track.notePeak(number);
    else if (alike(name, "REPLAYGAIN_ALBUM_PEAK"))
        named_.album.notePeak(number);
    else if (alike(name, "R128_TRACK_GAIN"))
        said.track.note(Source::R128, number / 256.0 + kUsualUnits - kOpusUnits);
    else if (alike(name, "R128_ALBUM_GAIN"))
        said.album.note(Source::R128, number / 256.0 + kUsualUnits - kOpusUnits);
    else if (alike(name, "REPLAYGAIN_REFERENCE_LOUDNESS") && unit.find_first_of("LlDd") != std::string_view::npos)
        reference_ = std::clamp((unit.find_first_of("Uu") != std::string_view::npos ? kUsualUnits : kUsualLoudness) - number, -20.0, 20.0);
}

Loudness LoudnessNotes::found() const
{
    Loudness all = named_;
    for (Loudness::Level *level : { &all.track, &all.album })
        if (level->source != Source::None)
            level->gain += reference_;
    // The first of two equal sources is the one that counts, so the better ones of the others only add.
    all.add(said);
    return all;
}

void readComments(const Look &look, uint64_t at, uint64_t end, const TagListeners &who)
{
    static constexpr std::string_view kPicture = "METADATA_BLOCK_PICTURE=";
    who.begin(TagKind::Comments);
    const uint8_t *p = at + 4 <= end ? look(at, 4) : nullptr;
    if (!p)
        return;
    at += 4 + uint64_t(le32(p)); // the writing program's name
    if (at + 4 > end || !(p = look(at, 4)))
        return;
    uint32_t count = le32(p);
    for (at += 4; count && at + 4 <= end && (p = look(at, 4)); --count) {
        const uint32_t length = le32(p);
        at += 4;
        if (length > end - at)
            return;
        const auto textAt = [&look](uint64_t where, size_t n) {
            const uint8_t *const text = look(where, n);
            return std::string_view(reinterpret_cast<const char *>(text), text ? n : 0);
        };
        if (who.wantsPictures() && length > kPicture.size() && alike(textAt(at, kPicture.size()), kPicture)) {
            std::vector<uint8_t> bytes;
            const uint64_t letters = length - kPicture.size();
            readPictureBlock(unlettered(look, at + kPicture.size(), letters, bytes), 0, letters / 4 * 3 + letters % 4 * 3 / 4, who);
        } else if (who.wants({}, length)) {
            const std::string_view comment = textAt(at, length);
            if (const size_t sign = comment.find('='); sign != std::string_view::npos)
                who.note(comment.substr(0, sign), comment.substr(sign + 1));
        }
        at += length;
    }
}

uint64_t endOfComments(const Look &look, uint64_t at, uint64_t end)
{
    const uint8_t *p = at + 4 <= end ? look(at, 4) : nullptr;
    if (!p)
        return 0;
    at += 4 + uint64_t(le32(p)); // the writing program's name
    if (at + 4 > end || !(p = look(at, 4)))
        return 0;
    uint32_t count = le32(p);
    for (at += 4; count; --count) {
        if (at + 4 > end || !(p = look(at, 4)))
            return 0;
        at += 4 + uint64_t(le32(p));
    }
    return at <= end ? at : 0;
}

// What it shows, its kind of file, a word about it, its size and colours, how long it is, and itself. Before each text stands its length.
void readPictureBlock(const Look &look, uint64_t at, uint64_t end, const TagListeners &who)
{
    const uint8_t *p = who.wantsPictures() && at + 32 <= end ? look(at, 8) : nullptr;
    if (!p)
        return;
    const uint32_t shows = be32(p), letters = be32(p + 4);
    at += 8;
    if (letters > end - at || (letters == 3 && (!(p = look(at, 3)) || std::memcmp(p, "-->", 3) == 0)))
        return; // only where it could be found
    at += letters;
    if (at + 4 > end || !(p = look(at, 4)))
        return;
    at += 4 + uint64_t(be32(p)) + 16;
    if (at + 4 > end || !(p = look(at, 4)))
        return;
    if (const uint32_t size = be32(p); size <= end - at - 4)
        bring(look, at + 4, at + 4 + size, shows, who);
}

uint64_t readApeTag(Window &file, uint64_t end, const TagListeners &who)
{
    const uint8_t *p = end >= 32 ? file.at(end - 32, 32) : nullptr;
    if (!p || std::memcmp(p, "APETAGEX", 8) != 0)
        return 0;
    const uint64_t size = le32(p + 12), whole = size + ((le32(p + 20) & 0x80000000u) ? 32 : 0);
    uint32_t count = le32(p + 16);
    if (size < 32 || whole > end)
        return 0;
    who.begin(TagKind::Ape);
    const Look look = [&file](uint64_t where, size_t n) { return file.at(where, n); };
    // Each item: the length of its text, its kind, its name up to a zero, its text.
    for (uint64_t at = end - size; count && at + 11 <= end - 32; --count) {
        const auto n = size_t(std::min<uint64_t>(end - 32 - at, 8 + 256));
        if (!(p = file.at(at, n)))
            break;
        const uint32_t length = le32(p), kind = (le32(p + 4) >> 1) & 3;
        const void *const zero = std::memchr(p + 8, 0, n - 8);
        if (!zero)
            break;
        const std::string name(reinterpret_cast<const char *>(p) + 8, static_cast<const char *>(zero));
        at += 8 + name.size() + 1;
        if (length > end - 32 - at)
            break;
        if (kind == 0 && who.wants(name, length) && (p = file.at(at, length)))
            who.note(name, { reinterpret_cast<const char *>(p), length });
        else if (kind == 1 && who.wantsPictures() && name.size() > 11 && alike(std::string_view(name).substr(0, 11), "Cover Art ("))
            readApePicture(look, at, at + length, name, who);
        at += length;
    }
    return whole;
}

uint64_t lastTag(Window &file, uint64_t begin, uint64_t end)
{
    const uint64_t left = end - std::min(end, begin);
    // Whether the last `size` bytes begin like this.
    const auto beginLike = [&](uint64_t size, std::string_view with) {
        const uint8_t *p = size <= left ? file.at(end - size, with.size()) : nullptr;
        return p && std::memcmp(p, with.data(), with.size()) == 0;
    };
    // Whether they begin with an entry of an APE tag: the length of its text, its kind, its name.
    const auto beginWithEntry = [&](uint64_t size) {
        const uint8_t *p = size <= left ? file.at(end - size, 10) : nullptr;
        return p && le32(p) < size && p[8] >= ' ' && p[8] <= '~' && p[9] >= ' ' && p[9] <= '~';
    };
    const uint8_t *p = left >= 32 ? file.at(end - 32, 32) : nullptr;
    if (p && std::memcmp(p, "APETAGEX", 8) == 0) {
        const uint64_t entries = le32(p + 12); // and these 32 bytes. A head in front of them is not counted
        if (beginLike(entries + 32, "APETAGEX"))
            return entries + 32;
        return entries == 32 || beginWithEntry(entries) ? entries : 0;
    }
    if (p && std::memcmp(p + 23, "LYRICS200", 9) == 0) {
        uint64_t size = 0;
        for (int i = 17; i < 23; ++i)
            size = size * 10 + uint64_t(std::clamp(p[i] - '0', 0, 9));
        size += 15;
        return beginLike(size, "LYRICSBEGIN") ? size : 0;
    }
    return beginLike(128, "TAG") ? 128 : 0;
}

uint64_t id3Size(const uint8_t *head) { return 10 + uint64_t(safe32(head + 6)) + ((head[5] & 0x10) ? 10 : 0); }

bool readId3Last(Window &file, uint64_t end, const TagListeners &who)
{
    const uint8_t *const p = end >= 128 ? file.at(end - 128, 128) : nullptr;
    if (!p || std::memcmp(p, "TAG", 3) != 0)
        return false;
    who.begin(TagKind::Id3Last);
    const std::string_view all(reinterpret_cast<const char *>(p), 128);
    const bool numbered = p[125] == 0 && p[126] != 0; // its later version ends the comment two letters early for that
    const struct {
        const char *name;
        size_t at, letters;
    } notes[] = { { "TITLE", 3, 30 }, { "ARTIST", 33, 30 }, { "ALBUM", 63, 30 }, { "YEAR", 93, 4 }, { "COMMENT", 97, numbered ? 28u : 30u } };
    for (const auto &one : notes) {
        const std::string_view text = all.substr(one.at, one.letters);
        who.note(one.name, text.substr(0, text.find('\0')));
    }
    if (numbered)
        who.note("TRACK", std::to_string(p[126]));
    who.note("GENRE", std::to_string(p[127]));
    return true;
}

void readInfo(Window &file, uint64_t at, uint64_t end, const TagListeners &who)
{
    who.begin(TagKind::Chunks);
    const uint8_t *p = who.wants("INAM", 1) && at + 4 <= end ? file.at(at, 4) : nullptr;
    if (!p || !isTag(p, "INFO"))
        return;
    for (at += 4; at + 8 <= end && (p = file.at(at, 8));) {
        const std::string name(reinterpret_cast<const char *>(p), 4);
        const uint32_t length = le32(p + 4);
        at += 8;
        if (length > end - at)
            return;
        if (who.wants(name, length) && (p = file.at(at, length))) {
            const std::string_view text(reinterpret_cast<const char *>(p), length);
            who.note(name, text.substr(0, text.find('\0')));
        }
        at += uint64_t(length) + (length & 1);
    }
}

void readId3Tag(Window &file, uint64_t at, const TagListeners &who)
{
    const uint8_t *p = file.at(at, 10);
    if (!p || std::memcmp(p, "ID3", 3) != 0 || p[3] < 2 || p[3] > 4 || (p[3] == 2 && (p[5] & 0x40))) // the last: packed
        return;
    who.begin(TagKind::Id3);
    const uint8_t version = p[3], flags = p[5];
    const uint64_t size = safe32(p + 6);
    std::vector<uint8_t> whole;
    Look look = [&file](uint64_t where, size_t n) { return file.at(where, n); };
    uint64_t end = at + 10 + size;
    at += 10;
    if (version < 4 && (flags & 0x80)) { // the guards of the whole tag: its own sizes do not count them
        if (size > kMostTag + (who.wantsPictures() ? kMostPicture : 0) || !(p = file.at(at, size_t(size))))
            return;
        whole = withoutGuards(p, size_t(size));
        look = lookInto(whole, file.reader());
        at = 0;
        end = whole.size();
    }
    if (version > 2 && (flags & 0x40)) { // a second head
        if (at + 4 > end || !(p = look(at, 4)))
            return;
        at += version == 4 ? safe32(p) : 4 + uint64_t(be32(p));
    }
    const size_t head = version == 2 ? 6 : 10;
    const auto isFrame = [&](uint64_t where) {
        if (where == end)
            return true;
        const uint8_t *const next = where + head <= end ? look(where, 4) : nullptr;
        return next && (next[0] == 0 || std::all_of(next, next + 3, [](uint8_t c) { return (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'); }));
    };
    while (at + head <= end) {
        p = look(at, head);
        if (!p || !p[0])
            return; // the rest is empty
        uint8_t copy[10] = {};
        std::memcpy(copy, p, head);
        uint64_t length = version == 2 ? be24(copy + 3) : version == 3 ? be32(copy + 4) : safe32(copy + 4);
        at += head;
        // Some programs, iTunes once among them, write version 4 with the sizes of version 3.
        if (version == 4 && !isFrame(at + length) && isFrame(at + be32(copy + 4)))
            length = be32(copy + 4);
        if (length > end - at)
            return;
        const std::string name(reinterpret_cast<const char *>(copy), version == 2 ? 3 : 4);
        const bool isPicture = name == "APIC" || name == "PIC", isPacked = version == 3 ? (copy[9] & 0xC0) != 0 : version == 4 && (copy[9] & 0x0C) != 0;
        const bool isGuarded = version == 4 && ((copy[9] & 2) || (flags & 0x80));
        const size_t again = version == 4 && (copy[9] & 1) ? 4 : 0; // bytes with its length once more
        // A letter may take two bytes.
        const bool isWanted = isPicture ? who.wantsPictures() && length <= kMostPicture + kMostWords : who.wants(name, (length + 1) / 2);
        if (isPacked || length <= 1 || !isWanted) {
            // It is stepped over.
        } else if (isPicture && !isGuarded) {
            readPictureFrame(look, at + again, at + length, version == 2, who); // from where it lies: it may be large
        } else if ((p = look(at, size_t(length)))) {
            std::vector<uint8_t> frame(p, p + size_t(length));
            if (isGuarded)
                frame = withoutGuards(frame.data(), frame.size());
            frame.erase(frame.begin(), frame.begin() + ptrdiff_t(std::min(frame.size(), again)));
            if (isPicture)
                readPictureFrame(lookInto(frame), 0, frame.size(), false, who);
            else if (!frame.empty() && !readOddFrame(name, frame, who))
                readTextFrame(name, frame, who);
        }
        at += length;
    }
}

} // namespace srpss_audio
