// Monkey's Audio files put together by hand (ape.h), and an encoder of the tests' own for what the SDK does not write any
// more: versions before 3.99, and 24 bit sound as from 2019 to 2022. It is written from the format's rules, sample by sample
// and with no thought of speed, and the SDK's own decoder says whether it is right (ape_test.cpp).
#include "ape.h"

#include <bit>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>

#include "../src/base/bytes.h"
#include "../src/codecs/ape/ape_numbers.h"

using namespace srpss_audio;

namespace test {

namespace {

using Line = std::vector<int32_t>; // one channel

int32_t wrapped(int64_t value) { return int32_t(uint32_t(uint64_t(value))); }
int sign(int64_t value) { return (value > 0) - (value < 0); }

// Every word of four bytes back to front.
Bytes turned(Bytes bytes)
{
    bytes.resize((bytes.size() + 3) / 4 * 4);
    for (size_t i = 0; i < bytes.size(); i += 4) {
        std::swap(bytes[i], bytes[i + 3]);
        std::swap(bytes[i + 1], bytes[i + 2]);
    }
    return bytes;
}

ApeSource part(const ApeSource &source, int64_t first, int64_t count)
{
    ApeSource one = source;
    one.raw = slice(source.raw, source.frameBytes(), first, count);
    return one;
}

int64_t perPacketOf(const ApeShape &shape)
{
    return shape.version >= 3980 ? shape.perPacket : shape.version >= 3950 ? 4 * 73728 : 73728;
}

class RangeEncoder {
public:
    Bytes bytes { 0 }; // the first one means nothing

    void piece(uint32_t first, uint32_t width) // of 65536 places
    {
        room();
        range_ >>= 16;
        low_ += range_ * first, range_ *= width;
    }
    void bits(uint32_t value, uint32_t n)
    {
        room();
        range_ >>= n;
        low_ += range_ * value;
    }
    void below(uint32_t value, uint32_t count)
    {
        room();
        range_ /= count;
        low_ += range_ * value;
    }
    void end()
    {
        room();
        put((low_ >> 23) + 1);
        bytes.insert(bytes.end(), 3, uint8_t(0));
    }

private:
    void put(uint32_t value)
    {
        for (size_t i = bytes.size(); value > 0xFF && ++bytes[--i] == 0;) { } // one more goes as far back as it must
        bytes.push_back(uint8_t(value));
    }
    void room()
    {
        for (; range_ <= 0x800000u; range_ <<= 8) {
            put(low_ >> 23);
            low_ = (low_ << 8) & 0x7FFFFFFFu;
        }
    }
    uint32_t low_ = 0, range_ = 0x80000000u;
};

// The numbers of one channel.
class NumberWriter {
public:
    void put(RangeEncoder &out, int32_t number, bool early)
    {
        const auto value = uint32_t(number > 0 ? 2 * int64_t(number) - 1 : -2 * int64_t(number));
        if (early) {
            uint32_t n = power_ > 0 ? power_ - 1 : 0;
            if (value >> n < 63) {
                symbol(out, kEarlySymbols, value >> n);
            } else {
                symbol(out, kEarlySymbols, 63);
                n = uint32_t(std::bit_width(value));
                out.bits(n, 5);
            }
            const uint32_t rest = n < 32 ? value & ((1u << n) - 1) : value;
            out.bits(rest & 0xFFFF, std::min(n, 16u));
            if (n > 16)
                out.bits(rest >> 16, n - 16);
        } else {
            const uint32_t size = std::max(sum_ / 32, 1u), times = value / size, rest = value % size;
            symbol(out, kSymbols, std::min(times, 63u));
            if (times >= 63)
                out.bits(times >> 16, 16), out.bits(times & 0xFFFF, 16);
            if (size < 65536) {
                out.below(rest, size);
            } else {
                const auto n = uint32_t(std::bit_width(size)) - 16;
                out.below(rest >> n, (size >> n) + 1);
                out.below(rest & ((1u << n) - 1), 1u << n);
            }
        }
        sum_ = sum_ - (sum_ + 16) / 32 + uint32_t((uint64_t(value) + 1) / 2);
        if (power_ > 0 && sum_ < 16u << power_)
            --power_;
        else if (sum_ >= 16u << (power_ + 1))
            ++power_;
    }

private:
    static void symbol(RangeEncoder &out, const ApeSymbols &symbols, uint32_t which)
    {
        out.piece(symbols.first[which], symbols.first[which + 1] - symbols.first[which]);
    }
    uint32_t sum_ = 16384, power_ = 10;
};

// What the short predictor could not foretell. `other`: the other channel as far as this one may look, empty: it may not.
Line foretold(const Line &sound, const Line &other, uint32_t version, bool wide)
{
    // Every number less 31 of 32 parts of the one before it.
    const auto steep = [](const Line &line) {
        Line out(line.size());
        for (size_t i = 0; i < line.size(); ++i)
            out[i] = wrapped(int64_t(line[i]) - (i ? wrapped(int64_t(line[i - 1]) * 31) >> 5 : 0));
        return out;
    };
    const auto at = [](const Line &line, size_t end, size_t back) { return end >= back ? line[end - back] : 0; };
    // What a prediction is made from: the newest number and the last differences.
    const auto slope = [&](const Line &line, size_t end, size_t which) {
        return which == 0 ? at(line, end, 0) : wrapped(int64_t(at(line, end, which - 1)) - at(line, end, which));
    };
    const Line mine = steep(sound), its = steep(other);
    int32_t own[4] = { 360, 317, -109, 98 }, beside[5] = {};
    Line out(sound.size());
    for (size_t i = 0; i < sound.size(); ++i) {
        int32_t numbers[9] = {};
        int64_t both = 0, second = 0;
        for (size_t k = 0; k < 4; ++k) {
            numbers[k] = i > 0 ? slope(mine, i - 1, k) : 0;
            both += int64_t(numbers[k]) * own[k];
        }
        for (size_t k = 0; k < 5 && !its.empty(); ++k) {
            numbers[4 + k] = slope(its, i, k);
            second += int64_t(numbers[4 + k]) * beside[k];
        }
        if (!wide)
            both = wrapped(both), second = wrapped(second);
        both += second >> 1;
        both = version < 3950 ? both >> 9 : (wide ? both : wrapped(both)) >> 10;
        out[i] = wrapped(int64_t(mine[i]) - both);
        for (size_t k = 0; k < 9; ++k) {
            const int step = sign(out[i]) * (version < 3950 && numbers[k] == 0 ? 1 : sign(numbers[k]));
            (k < 4 ? own[k] : beside[k - 4]) += step;
        }
    }
    return out;
}

// What a long filter could not foretell, in place.
void filtered(Line &line, size_t taps, uint32_t shift, bool early, bool wide)
{
    Line past(taps + line.size()), steps(taps + line.size()), weights(taps);
    int32_t mean = 0;
    const int64_t half = int64_t(1) << (shift - 1);
    for (size_t i = 0; i < line.size(); ++i) {
        const int32_t in = line[i];
        int64_t sum = 0;
        for (size_t k = 0; k < taps; ++k)
            sum += int64_t(past[i + k]) * weights[k];
        sum = wrapped(sum) + half;
        const int32_t out = wrapped(int64_t(in) - ((wide ? sum : wrapped(sum)) >> shift));
        for (size_t k = 0; k < taps && out != 0; ++k)
            weights[k] = int16_t(weights[k] + sign(out) * steps[i + k]);

        const size_t now = i + taps;
        past[now] = std::clamp(in, -32768, 32767);
        const int64_t size = std::abs(int64_t(in));
        if (early) {
            steps[now] = 4 * sign(in);
            steps[now - 4] /= 2;
        } else {
            steps[now] = sign(in) * (size > int64_t(mean) * 3 ? 32 : size > int64_t(mean) * 4 / 3 ? 16 : 8);
            mean += int32_t((size - mean) / 16);
            steps[now - 1] /= 2, steps[now - 2] /= 2;
        }
        steps[now - 8] /= 2;
        line[i] = out;
    }
}

Bytes ownPacket(const ApeSource &source, const ApeShape &shape)
{
    CHECK(source.channels <= 2 && source.bits <= 24 && !source.isFloat);
    const auto count = size_t(source.frames());
    const size_t width = source.bits / 8;
    std::vector<Line> lines(source.channels, Line(count));
    for (size_t i = 0; i < count * source.channels; ++i) {
        uint32_t value = 0;
        for (size_t k = 0; k < width; ++k)
            value |= uint32_t(source.raw[i * width + k]) << (32 - source.bits + 8 * k);
        lines[i % source.channels][i / source.channels] = int32_t(width == 1 ? value ^ 0x80000000u : value) >> (32 - source.bits);
    }
    uint32_t codes = 0;
    if (std::all_of(source.raw.begin(), source.raw.end(), [&](uint8_t byte) { return byte == (width == 1 ? 128 : 0); }))
        codes = source.channels == 2 ? 3 : 1;
    else if (source.channels == 2 && lines[0] == lines[1])
        codes = 4;
    const uint32_t sum = ~crc32LowFirst(0xFFFFFFFFu, source.raw.data(), source.raw.size()) >> 1;
    Writer head;
    head.be(sum | (codes ? 0x80000000u : 0), 4).be(codes, codes ? 4 : 0);

    if (source.channels == 2) { // the middle and the difference
        for (size_t i = 0; i < count; ++i) {
            const int32_t difference = lines[1][i] - lines[0][i];
            lines[0][i] += difference / 2, lines[1][i] = difference;
        }
        if (codes == 4)
            lines.pop_back();
        else if (shape.version >= 3950) { // the difference comes first and sees the middle of the frame before
            Line before = lines[0];
            before.insert(before.begin(), 0);
            before.pop_back();
            const Line middle = foretold(lines[0], lines[1], shape.version, shape.wide);
            lines = { foretold(lines[1], before, shape.version, shape.wide), middle };
        }
    }
    if (lines.size() == 1 || shape.version < 3950)
        for (Line &line : lines)
            line = foretold(line, {}, shape.version, shape.wide);
    std::vector<std::pair<size_t, uint32_t>> filters; // the last one of the decoder is the first one here
    if (shape.level == 5000)
        filters = { { 1280, 15 }, { 256, 13 }, { 16, 11 } };
    else if (shape.level == 4000)
        filters = { { 256, 13 }, { 32, 10 } };
    else if (shape.level > 1000)
        filters = { { shape.level == 3000 ? 64 : 16, 11 } };
    RangeEncoder out;
    std::vector<NumberWriter> writers(lines.size());
    for (Line &line : lines)
        for (const auto &[taps, shift] : filters)
            filtered(line, taps, shift, shape.version < 3980, shape.wide);
    for (size_t i = 0; i < count && !(codes & 3); ++i)
        for (size_t c = 0; c < lines.size(); ++c)
            writers[c].put(out, lines[c][i], shape.version < 3990);
    out.end();
    return head.bytes(out.bytes).data;
}

} // namespace

ApeSource sourceOf(const Sound &sound)
{
    ApeSource source { sound.rate, sound.channels, (sound.bits + 7) / 8 * 8, {} };
    source.raw = makeWav(sound);
    source.raw.erase(source.raw.begin(), source.raw.begin() + 44);
    return source;
}

Bytes wavHead(const ApeSource &source, uint32_t speakers)
{
    Writer out;
    const uint32_t tag = source.isFloat ? 3 : 1, formBytes = speakers ? 40 : 16;
    out.text("RIFF").le(20 + formBytes + source.raw.size(), 4).text("WAVEfmt ").le(formBytes, 4).le(speakers ? 0xFFFE : tag, 2);
    out.le(source.channels, 2).le(source.rate, 4).le(uint64_t(source.rate) * source.frameBytes(), 4).le(source.frameBytes(), 2);
    out.le(source.bits, 2);
    if (speakers)
        out.le(22, 2).le(source.bits, 2).le(speakers, 4).le(tag, 2).be(0x0000000010008000u, 8).be(0x00AA00389B71u, 6);
    return out.text("data").le(source.raw.size(), 4).data;
}

std::vector<Mark> apeMarks(const Bytes &file)
{
    CHECK(isTag(file.data(), "MAC ") && le16(file.data() + 4) >= 3980);
    const uint8_t *head = file.data() + le32(file.data() + 8), *table = head + le32(file.data() + 12);
    const int64_t perPacket = le32(head + 4), last = le32(head + 8), count = le32(head + 12);
    std::vector<Mark> marks;
    for (int64_t i = 0; i < count; ++i)
        marks.push_back({ le32(table + 4 * i), i * perPacket });
    marks.push_back({ size_t(table - file.data()) + le32(file.data() + 16) + le32(file.data() + 20) + size_t(le64(file.data() + 24)),
                      (count - 1) * perPacket + last });
    return marks;
}

Bytes makeApe(const ApeSource &source, const ApeShape &shape, const std::vector<Bytes> &packets)
{
    const int64_t perPacket = perPacketOf(shape), last = source.frames() - perPacket * int64_t(packets.size() - 1);
    CHECK(last > 0 && last <= perPacket);
    Bytes sound;
    std::vector<uint32_t> places;
    for (const Bytes &packet : packets) {
        places.push_back(uint32_t(sound.size()));
        sound.insert(sound.end(), packet.begin(), packet.end());
        sound.insert(sound.end(), shape.between, uint8_t(0xA5));
    }
    sound = turned(sound);
    const size_t tableBytes = 4 * (packets.size() + shape.spare);
    const uint32_t flags = 2 | (shape.head.empty() ? 32 : 0);
    Writer out;
    out.text("MAC ").le(shape.version, 2);
    const auto table = [&](size_t first) {
        for (const uint32_t place : places)
            out.le(first + place, 4);
        out.le(0, int(4 * shape.spare));
    };
    if (shape.version >= 3980) {
        out.le(0, 2).le(52, 4).le(24, 4).le(tableBytes, 4).le(shape.head.size(), 4).le(sound.size(), 8).le(0, 4).le(0, 16);
        out.le(shape.level, 2).le(flags, 2).le(uint64_t(perPacket), 4).le(uint64_t(last), 4).le(packets.size(), 4);
        out.le(source.bits, 2).le(source.channels, 2).le(source.rate, 4);
        table(76 + tableBytes + shape.head.size());
        out.bytes(shape.head);
    } else {
        CHECK(shape.counted || !shape.spare);
        const uint32_t depth = source.bits == 8 ? 1 : source.bits == 24 ? 8 : 0;
        out.le(shape.level, 2).le(flags | depth | (shape.peak ? 4 : 0) | (shape.counted ? 16 : 0), 2).le(source.channels, 2);
        out.le(source.rate, 4).le(shape.head.size(), 4).le(0, 4).le(packets.size(), 4).le(uint64_t(last), 4);
        out.le(32767, shape.peak ? 4 : 0).le(tableBytes / 4, shape.counted ? 4 : 0).bytes(shape.head);
        table(out.data.size() + tableBytes);
    }
    return out.bytes(sound).data;
}

std::vector<Bytes> sdkPackets(const ApeSource &source, const ApeShape &shape)
{
    std::vector<Bytes> packets;
    CHECK(shape.perPacket > 0 && shape.perPacket <= 73728);
    for (int64_t at = 0; at < source.frames(); at += shape.perPacket) {
        const Bytes file = sdkPack(part(source, at, shape.perPacket), int(shape.level));
        CHECK_SAME(le32(file.data() + 76), 80u); // its only packet
        packets.push_back(turned(Bytes(file.begin() + 80, file.end())));
    }
    return packets;
}

std::vector<Bytes> ownPackets(const ApeSource &source, const ApeShape &shape)
{
    std::vector<Bytes> packets;
    const int64_t perPacket = perPacketOf(shape);
    for (int64_t at = 0; at < source.frames(); at += perPacket)
        packets.push_back(ownPacket(part(source, at, perPacket), shape));
    return packets;
}

int pack(int argc, char **argv)
{
    std::string from, to;
    int level = 0;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string option = argv[i];
        if (option == "--pack")
            from = argv[i + 1];
        else if (option == "--to")
            to = argv[i + 1];
        else if (option == "--level")
            level = std::atoi(argv[i + 1]);
    }
    std::ifstream in(from, std::ios::binary);
    const Bytes wav { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
    ApeSource source;
    for (size_t at = 12; at + 8 <= wav.size();) {
        const uint8_t *chunk = wav.data() + at;
        const size_t begin = at + 8, bytes = std::min<size_t>(le32(chunk + 4), wav.size() - begin);
        if (isTag(chunk, "fmt ")) {
            source.channels = le16(chunk + 10), source.rate = le32(chunk + 12), source.bits = le16(chunk + 22);
            source.isFloat = le16(chunk + 8) == 3 || (le16(chunk + 8) == 0xFFFE && le16(chunk + 32) == 3);
        } else if (isTag(chunk, "data") && source.channels) {
            source.raw.assign(wav.begin() + ptrdiff_t(begin), wav.begin() + ptrdiff_t(begin + bytes));
            const Bytes file = sdkPack(source, level, Bytes(wav.begin(), wav.begin() + ptrdiff_t(begin)),
                                       Bytes(wav.begin() + ptrdiff_t(begin + bytes), wav.end()));
            std::ofstream out(to, std::ios::binary);
            out.write(reinterpret_cast<const char *>(file.data()), std::streamsize(file.size()));
            return out.flush() ? 0 : 2;
        }
        at = begin + bytes + (bytes & 1);
    }
    std::printf("%s is no WAV file this can pack\n", from.c_str());
    return 1;
}

} // namespace test
