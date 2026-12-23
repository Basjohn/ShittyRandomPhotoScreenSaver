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
constexpr uint64_t kMostTag = 16u << 20; // of a tag that can only be read whole

using Source = Loudness::Source;

bool alike(std::string_view one, std::string_view other)
{
    const auto lower = [](char c) { return c >= 'A' && c <= 'Z' ? char(c - 'A' + 'a') : c; };
    return std::equal(one.begin(), one.end(), other.begin(), other.end(), [&](char a, char b) { return lower(a) == lower(b); });
}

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

// A text of an ID3 frame up to its end or its zero. Letters beyond ASCII do not matter here.
std::string textOf(const std::vector<uint8_t> &frame, size_t &at, uint8_t encoding)
{
    std::string text;
    if (encoding == 0 || encoding == 3) {
        for (; at < frame.size() && frame[at]; ++at)
            text += char(frame[at]);
        ++at;
        return text;
    }
    bool big = encoding == 2;
    for (; at + 1 < frame.size(); at += 2) {
        const uint32_t unit = big ? be16(&frame[at]) : le16(&frame[at]);
        if (unit == 0)
            break;
        if (unit == 0xFFFE)
            big = !big;
        else if (unit != 0xFEFF)
            text += unit < 128 ? char(unit) : '?';
    }
    at += 2;
    return text;
}

// "Relative volume adjustment": a name, then for each channel a kind, a gain in 1/512 dB and a highest sample of so many bits.
void readVolume(const std::vector<uint8_t> &frame, Loudness &said)
{
    size_t at = 0;
    const std::string name = textOf(frame, at, 0);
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

} // namespace

void LoudnessNotes::note(std::string_view name, std::string_view text)
{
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

void eachComment(const Look &look, uint64_t at, uint64_t end, const std::function<void(std::string_view)> &found)
{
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
        if (length <= kMostText && (p = look(at, length)))
            found({ reinterpret_cast<const char *>(p), length });
        at += length;
    }
}

void readComments(const Look &look, uint64_t at, uint64_t end, LoudnessNotes &notes)
{
    eachComment(look, at, end, [&notes](std::string_view comment) {
        if (const size_t sign = comment.find('='); sign != std::string_view::npos)
            notes.note(comment.substr(0, sign), comment.substr(sign + 1));
    });
}

uint64_t readApeTag(Window &file, uint64_t end, LoudnessNotes &notes)
{
    const uint8_t *p = end >= 32 ? file.at(end - 32, 32) : nullptr;
    if (!p || std::memcmp(p, "APETAGEX", 8) != 0)
        return 0;
    const uint64_t size = le32(p + 12), whole = size + ((le32(p + 20) & 0x80000000u) ? 32 : 0);
    uint32_t count = le32(p + 16);
    if (size < 32 || whole > end)
        return 0;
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
        if (kind == 0 && length <= kMostText && (p = file.at(at, length)))
            notes.note(name, { reinterpret_cast<const char *>(p), length });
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

void readId3Tag(Window &file, uint64_t at, LoudnessNotes &notes)
{
    const uint8_t *p = file.at(at, 10);
    if (!p || std::memcmp(p, "ID3", 3) != 0 || p[3] < 2 || p[3] > 4 || (p[3] == 2 && (p[5] & 0x40))) // the last: packed
        return;
    const uint8_t version = p[3], flags = p[5];
    const uint64_t size = safe32(p + 6);
    std::vector<uint8_t> whole;
    Look look = [&file](uint64_t where, size_t n) { return file.at(where, n); };
    uint64_t end = at + 10 + size;
    at += 10;
    if (version < 4 && (flags & 0x80)) { // the guards of the whole tag: its own sizes do not count them
        if (size > kMostTag || !(p = file.at(at, size_t(size))))
            return;
        whole = withoutGuards(p, size_t(size));
        look = [&whole](uint64_t where, size_t n) { return where <= whole.size() && n <= whole.size() - where ? whole.data() + where : nullptr; };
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
        const bool text = name == "TXXX" || name == "TXX", comment = name == "COMM" || name == "COM", volume = name == "RVA2";
        const bool packed = version == 3 ? (copy[9] & 0xC0) != 0 : version == 4 && (copy[9] & 0x0C) != 0;
        if ((text || comment || volume) && !packed && length > 1 && length <= 2 * kMostText && (p = look(at, size_t(length)))) {
            std::vector<uint8_t> frame(p, p + size_t(length));
            if (version == 4 && ((copy[9] & 2) || (flags & 0x80)))
                frame = withoutGuards(frame.data(), frame.size());
            if (version == 4 && (copy[9] & 1)) // its length once more
                frame.erase(frame.begin(), frame.begin() + ptrdiff_t(std::min<size_t>(frame.size(), 4)));
            if (volume) {
                readVolume(frame, notes.said);
            } else if (!frame.empty()) {
                size_t from = comment ? 4 : 1; // behind the encoding, and a comment's language
                const std::string called = textOf(frame, from, frame[0]);
                notes.note(called, textOf(frame, from, frame[0]));
            }
        }
        at += length;
    }
}

} // namespace srpss_audio
