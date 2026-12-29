#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <climits>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "../src/base/watch.h"
#include "../src/io/reader.h"
#include "../src/track.h"
#include "harness.h"
#include "search/input.h"

namespace test {

using Bytes = std::vector<uint8_t>;

// Numbers that look random and are the same in every run (splitmix64).
class Random {
public:
    explicit Random(uint64_t seed) : state_(seed) { }
    uint64_t next()
    {
        uint64_t z = (state_ += 0x9E3779B97F4A7C15ull);
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return z ^ (z >> 31);
    }
    int64_t below(int64_t limit) { return limit > 0 ? int64_t(next() % uint64_t(limit)) : 0; }
    double unit() { return double(next() >> 11) / 9007199254740992.0; } // 0 up to 1

private:
    uint64_t state_;
};

// The numbers of one round of chance: others for each word (wordOfRun), each round and each file.
inline Random numbersOf(const std::string &word, int round, uint64_t salt)
{
    return Random(seedOf(word + " " + std::to_string(round) + " " + std::to_string(salt)));
}

// A computed sound in whole numbers of `bits` bits. Its parts are what a packing format treats differently: tones, loud
// and quiet noise, silence, one value held, equal channels, and both ends of the scale.
struct Sound {
    uint32_t rate = 0, channels = 0, bits = 0;
    std::vector<int32_t> samples; // channel after channel, frame after frame

    int64_t frames() const { return int64_t(samples.size() / channels); }

    // As the core holds it: 16 or 32 bits, full scale at the type's full scale.
    Bytes stored() const
    {
        Bytes out;
        if (bits <= 16) {
            out.resize(samples.size() * 2);
            for (size_t i = 0; i < samples.size(); ++i) {
                const auto value = int16_t(uint32_t(samples[i]) << (16 - bits));
                std::memcpy(out.data() + i * 2, &value, 2);
            }
        } else {
            out.resize(samples.size() * 4);
            for (size_t i = 0; i < samples.size(); ++i) {
                const auto value = int32_t(uint32_t(samples[i]) << (32 - bits));
                std::memcpy(out.data() + i * 4, &value, 4);
            }
        }
        return out;
    }

    srpss_audio::Format format() const
    {
        using namespace srpss_audio;
        return { rate, channels, usualLayout(channels), bits <= 16 ? SampleType::S16 : SampleType::S32, bits, false };
    }
};

inline Sound makeSound(uint32_t rate, uint32_t channels, uint32_t bits, int64_t frames, uint64_t seed = 1)
{
    Sound sound { rate, channels, bits, {} };
    sound.samples.reserve(size_t(frames) * channels);
    Random random(seed);
    const double top = std::ldexp(1.0, int(bits) - 1) - 1.0;
    const auto most = int64_t(top);
    const int64_t part = std::max<int64_t>(frames / 9, 1);
    for (int64_t i = 0; i < frames; ++i) {
        const double t = double(i) / double(rate);
        double common = 0;
        for (uint32_t c = 0; c < channels; ++c) {
            const double tone = std::sin(6.283185307179586 * (220.0 + 137.0 * c) * t);
            double value = 0;
            switch (std::min<int64_t>(i / part, 8)) {
            case 0: value = 0.6 * tone; break;
            case 1: value = 0.3 * tone + 0.01 * (random.unit() - 0.5); break;
            case 2: value = 2.0 * random.unit() - 1.0; break;
            case 3: value = 0.0; break;
            case 4: value = 0.25; break;
            case 5: value = common = c == 0 ? 0.5 * tone + 0.1 * random.unit() : common; break;
            case 6: value = (i / 50) % 2 ? 1.0 : -1.1; break;
            case 7: value = 0.9 * tone * std::exp(-6.0 * double(i % part) / double(part)); break;
            default: value = 0.001 * (random.unit() - 0.5); break;
            }
            sound.samples.push_back(int32_t(std::clamp<int64_t>(std::llround(value * top), -most - 1, most)));
        }
    }
    return sound;
}

// Loud all the time, so that silence and sound cannot be taken for each other.
inline Sound makeLoud(uint32_t rate, uint32_t channels, uint32_t bits, int64_t frames, uint64_t seed = 1)
{
    Sound sound { rate, channels, bits, {} };
    Random random(seed);
    for (int64_t i = 0; i < frames; ++i)
        for (uint32_t c = 0; c < channels; ++c) {
            const double value = 20000 * std::sin(double(i) * (0.05 + 0.02 * c)) + double(random.below(4000)) + 100;
            sound.samples.push_back(int32_t(std::ldexp(value, int(bits) - 16)));
        }
    return sound;
}

// Bytes in either order, for writing files.
class Writer {
public:
    Bytes data;

    Writer &le(uint64_t value, int n)
    {
        for (int i = 0; i < n; ++i)
            data.push_back(i < 8 ? uint8_t(value >> (8 * i)) : uint8_t(0));
        return *this;
    }
    Writer &be(uint64_t value, int n)
    {
        for (int i = n - 1; i >= 0; --i)
            data.push_back(i < 8 ? uint8_t(value >> (8 * i)) : uint8_t(0));
        return *this;
    }
    Writer &text(const std::string &value)
    {
        for (const char one : value)
            data.push_back(uint8_t(one));
        return *this;
    }
    Writer &bytes(const Bytes &value)
    {
        data.insert(data.end(), value.begin(), value.end());
        return *this;
    }
};

class MemoryReader : public srpss_audio::Reader {
public:
    explicit MemoryReader(Bytes data) : data_(std::move(data)) { }
    uint64_t size() const override { return data_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (at >= data_.size() || n == 0)
            return 0;
        n = std::min(n, data_.size() - size_t(at));
        std::memcpy(to, data_.data() + at, n);
        return n;
    }

private:
    Bytes data_;
};

// Counts the bytes that are read of a file, as they would be read of the disk.
class CountedReader final : public srpss_audio::Reader {
public:
    CountedReader(Bytes data, size_t &count) : inner_(std::move(data)), count_(count) { }
    uint64_t size() const override { return inner_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        const size_t got = inner_.read(at, to, n);
        count_ += got;
        return got;
    }

private:
    MemoryReader inner_;
    size_t &count_;
};

// A disk that gives nothing beyond a point until it is told to.
struct Gate {
    std::mutex mutex;
    std::condition_variable changed;
    uint64_t open = 0; // bytes that may be read
    bool waited = false;

    void release(uint64_t bytes)
    {
        std::lock_guard lock(mutex);
        open = bytes;
        waited = false;
        changed.notify_all();
    }
    bool blocked()
    {
        std::lock_guard lock(mutex);
        return waited;
    }
};

class GatedReader final : public srpss_audio::Reader {
public:
    GatedReader(Bytes data, std::shared_ptr<Gate> gate) : inner_(std::move(data)), gate_(std::move(gate)) { }
    uint64_t size() const override { return inner_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        {
            std::unique_lock lock(gate_->mutex);
            const uint64_t end = std::min<uint64_t>(at + n, inner_.size());
            while (end > gate_->open) {
                gate_->waited = true;
                gate_->changed.wait(lock);
            }
        }
        return inner_.read(at, to, n);
    }

private:
    MemoryReader inner_;
    std::shared_ptr<Gate> gate_;
};

// A disk that gives nothing from one byte on for a while: so many times whoever asks for it gets nothing.
struct Drive {
    uint64_t lost = UINT64_MAX;
    int spared = 0; // so many reads beyond that byte go well before
    int misses = 0;
    bool isOther = false; // another file lies there when somebody tries again
    bool isGone = false;  // nobody need try again
    std::atomic<int> asked { 0 }, tried { 0 };
};

class TiredReader final : public srpss_audio::Reader {
public:
    TiredReader(Bytes data, std::shared_ptr<Drive> drive) : inner_(std::move(data)), drive_(std::move(drive)) { }
    uint64_t size() const override { return inner_.size(); }
    bool failed() const override { return failed_; }
    bool canTry() const override { return !drive_->isGone && tries_ < srpss_audio::kTries; }
    bool again() override
    {
        ++drive_->tried;
        if (drive_->isOther)
            tries_ = srpss_audio::kTries;
        if (!canTry())
            return false;
        ++tries_;
        failed_ = false;
        return true;
    }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (at >= size() || n == 0)
            return 0;
        n = size_t(std::min<uint64_t>(n, size() - at));
        if (at + n <= drive_->lost)
            return inner_.read(at, to, n);
        if (drive_->spared > 0) {
            --drive_->spared;
            return inner_.read(at, to, n);
        }
        ++drive_->asked;
        if (!failed_ && drive_->misses == 0) {
            tries_ = 0;
            return inner_.read(at, to, n);
        }
        if (!failed_)
            --drive_->misses;
        failed_ = true;
        return at < drive_->lost ? inner_.read(at, to, size_t(drive_->lost - at)) : 0;
    }

private:
    MemoryReader inner_;
    const std::shared_ptr<Drive> drive_;
    bool failed_ = false;
    int tries_ = 0;
};

inline const std::atomic<bool> kNoStop { false };

inline std::unique_ptr<srpss_audio::Track> openTrack(Bytes file, srpss_audio::Reason &reason, uint64_t part = 0)
{
    return srpss_audio::Track::open(std::make_unique<MemoryReader>(std::move(file)), reason, part);
}

// Everything from the track's place to its end, asked for in pieces of changing size.
inline Bytes readOn(srpss_audio::Track &track, uint64_t seed = 7, int64_t most = INT64_MAX)
{
    Random random(seed);
    const size_t frame = track.format().frameBytes();
    Bytes out;
    while (!track.ended() && most > 0) {
        const auto wanted = size_t(std::min<int64_t>(1 + random.below(9000), most));
        const size_t had = out.size();
        out.resize(had + wanted * frame);
        const size_t got = track.read(out.data() + had, wanted);
        out.resize(had + got * frame);
        most -= int64_t(got);
        if (got < wanted)
            CHECK(track.ended());
    }
    return out;
}

// All of a file's sound.
inline Bytes unpacked(const Bytes &file)
{
    srpss_audio::Reason reason;
    const auto track = openTrack(file, reason);
    if (!track)
        fail("open", 0, reason.text);
    return readOn(*track);
}

inline void checkBytes(const Bytes &got, const Bytes &wanted, size_t frame, const char *what)
{
    const size_t n = std::min(got.size(), wanted.size());
    for (size_t i = 0; i < n; ++i)
        if (got[i] != wanted[i])
            fail(what, 0, "differs from frame " + std::to_string(i / frame) + " on, of " + std::to_string(wanted.size() / frame));
    if (got.size() != wanted.size())
        fail(what, 0, std::to_string(got.size() / frame) + " frames instead of " + std::to_string(wanted.size() / frame));
}

inline Bytes slice(const Bytes &all, size_t frame, int64_t first, int64_t count)
{
    const size_t begin = std::min(size_t(first) * frame, all.size()), end = std::min(begin + size_t(count) * frame, all.size());
    return Bytes(all.begin() + ptrdiff_t(begin), all.begin() + ptrdiff_t(end));
}

// Jumps to places all over the track give exactly the sound a straight reading has there.
inline void proveJumps(const Bytes &file, const Bytes &whole, int jumps = 40)
{
    srpss_audio::Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    const size_t frame = track->format().frameBytes();
    const auto frames = int64_t(whole.size() / frame);
    Random random(uint64_t(frames) + 3);
    std::vector<int64_t> places { frames - 1, 0, 1, frames / 2, frames, frames + 5000, 4095, 4096, 4097, 0 };
    for (int i = 0; i < jumps; ++i)
        places.push_back(random.below(frames));
    for (const int64_t place : places) {
        if (place > frames && track->frames() < 0)
            continue; // nobody knows yet that it is behind the end
        const Case at("jump to " + std::to_string(place));
        track->seek(place);
        const int64_t from = std::clamp<int64_t>(place, 0, frames);
        CHECK_SAME(track->position(), from);
        const Bytes wanted = slice(whole, frame, from, 1 + random.below(6000));
        const Bytes got = readOn(*track, uint64_t(place) + 11, int64_t(wanted.size() / frame));
        checkBytes(got, wanted, frame, "after a jump");
        CHECK(!track->ending().failed());
    }
}

// Jumps to all over the song give what playing on gives there, before it was played and afterwards, and leave its length alone.
inline void proveSameFrames(const Bytes &file, const Bytes &wanted, size_t frameBytes)
{
    const auto frames = int64_t(wanted.size() / frameBytes);
    for (const bool isPlayed : { false, true }) {
        srpss_audio::Reason reason;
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

// A lossless file: every sample, the length from the beginning on, the format and every jump.
inline void proveExact(const Bytes &file, const srpss_audio::Format &format, const Bytes &wanted)
{
    srpss_audio::Reason reason;
    const auto track = openTrack(file, reason);
    if (!track)
        fail("open", 0, reason.text);
    const srpss_audio::Format &got = track->format();
    CHECK_SAME(got.rate, format.rate);
    CHECK_SAME(got.channels, format.channels);
    CHECK_SAME(got.layout, format.layout);
    CHECK_SAME(int(got.type), int(format.type));
    CHECK_SAME(got.bits, format.bits);
    const size_t frame = format.frameBytes();
    CHECK_SAME(track->frames(), int64_t(wanted.size() / frame));
    checkBytes(readOn(*track), wanted, frame, "the whole track");
    CHECK(!track->ending().failed());
    CHECK_SAME(track->frames(), int64_t(wanted.size() / frame));
    proveJumps(file, wanted);
}

inline double valueAt(const Bytes &data, srpss_audio::SampleType type, size_t index)
{
    const auto as = [&](auto value) {
        std::memcpy(&value, data.data() + index * sizeof value, sizeof value);
        return double(value);
    };
    switch (type) {
    case srpss_audio::SampleType::S16: return as(int16_t()) / 32768.0;
    case srpss_audio::SampleType::S32: return as(int32_t()) / 2147483648.0;
    case srpss_audio::SampleType::F32: return as(float());
    case srpss_audio::SampleType::F64: break;
    }
    return as(double());
}

// What a lossy format may need: frames behind a gap until it has found back, and how far it may stay from the original.
struct Leeway {
    int64_t settle = 0;
    double spare = 0;
};
// The furthest a lossy format was from the original where it should have found back.
inline double furthestBehindGap = 0;

// `got` is all of a track, `whole` the same without damage. Outside the gaps it is the original and inside them silence.
// For 10 ms beside a gap, and where the sound breaks off, it is quieter than the original, and next to nothing at the gap.
inline void checkBridged(const srpss_audio::Track &track, const Bytes &got, const Bytes &whole, const Leeway &leeway = {})
{
    const srpss_audio::Format &format = track.format();
    const std::vector<srpss_audio::Gap> &gaps = track.gaps();
    const auto edge = int64_t(format.rate / 100), frames = int64_t(got.size() / format.frameBytes());
    const double step = 1.0 / 32768.0 + leeway.spare;
    CHECK(got.size() <= whole.size());
    double loudest = 0;
    for (size_t k = 0; leeway.settle && k < whole.size() / srpss_audio::sampleBytes(format.type); ++k)
        loudest = larger(loudest, std::abs(valueAt(whole, format.type, k)));
    size_t gap = 0;
    int64_t begins = 0; // of this stretch of sound
    for (int64_t i = 0; i < frames; ++i) {
        for (; gap < gaps.size() && i >= gaps[gap].frame + gaps[gap].frames; ++gap) {
            if (!gaps[gap].exact)
                return; // nobody knows where what follows belongs
            begins = gaps[gap].frame + gaps[gap].frames;
        }
        const int64_t ends = gap < gaps.size() ? gaps[gap].frame : track.ending().failed() ? frames : INT64_MAX;
        const int64_t left = ends - i, since = gap > 0 ? i - begins : INT64_MAX;
        for (uint32_t c = 0; c < format.channels; ++c) {
            const size_t k = size_t(i) * format.channels + c;
            const double is = valueAt(got, format.type, k), was = valueAt(whole, format.type, k);
            bool good = false;
            if (left <= 0)
                good = is == 0;
            else if (since == 0)
                good = std::abs(is) <= 1.5 / double(edge) + step;
            else if (since < leeway.settle)
                good = std::abs(is) <= loudest * 1.25; // it may still be wrong, but nobody is frightened
            else if (left == 1)
                good = std::abs(is) <= std::abs(was) / double(std::min(edge, ends - begins) + 1) + step;
            else if (left <= edge || since < edge)
                good = std::abs(is) <= std::abs(was) + step && is * was >= -step;
            else if (leeway.spare > 0)
                furthestBehindGap = std::max(furthestBehindGap, std::abs(is - was)), good = std::abs(is - was) <= leeway.spare;
            else
                good = is == was;
            if (!good)
                fail("a damaged file", 0, "frame " + std::to_string(i) + " of " + std::to_string(frames) + " is " + std::to_string(is)
                         + ", undamaged " + std::to_string(was) + "; " + std::to_string(left) + " before a gap or the end, "
                         + std::to_string(gap > 0 ? since : -1) + " behind one");
        }
    }
}

// Jumps before, into and behind the gaps of a damaged file give what was heard there, and find no gap twice.
inline void proveGapsAgain(const Bytes &file, const Bytes &got, const Bytes &whole, const std::vector<srpss_audio::Gap> &gaps,
                           const Leeway &leeway = {})
{
    srpss_audio::Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    const size_t frame = track->format().frameBytes();
    const auto edge = int64_t(track->format().rate / 100), frames = int64_t(got.size() / frame);
    Random random(file.size() + 5);
    std::vector<int64_t> places;
    for (const srpss_audio::Gap &gap : gaps)
        places.insert(places.end(), { gap.frame + gap.frames / 2, gap.frame, gap.frame + gap.frames, gap.frame + gap.frames + edge,
                                      gap.frame - edge - 100, random.below(frames), 0 });
    for (const int64_t place : places) {
        const auto *beside = std::find_if(gaps.data(), gaps.data() + gaps.size(), [&](const srpss_audio::Gap &gap) {
            return place > gap.frame - edge && place < gap.frame + gap.frames + edge;
        });
        const bool atItsEnd = beside != gaps.data() + gaps.size() && place == beside->frame + beside->frames;
        const bool inAFade = beside != gaps.data() + gaps.size() && !atItsEnd && (place < beside->frame || place > beside->frame + beside->frames);
        if (place < 0 || place >= frames || inAFade)
            continue;
        const Case at("jump to " + std::to_string(place));
        track->seek(place);
        const Bytes again = readOn(*track, uint64_t(place) + 1, 3000);
        if (leeway.spare > 0 || (atItsEnd && leeway.settle))
            continue; // not the same to the last bit
        checkBytes(again, slice(atItsEnd ? whole : got, frame, place, 3000), frame, "after a jump"); // nothing to fade from there
    }
    track->seek(0);
    readOn(*track);
    CHECK(track->gaps() == gaps);
}

// The file cut off at many places: what was there is played, and the track says that something is missing.
inline void proveCuts(const Bytes &file, const Bytes &whole, int cuts = 40)
{
    Random random(file.size());
    for (int i = 0; i < cuts; ++i) {
        const auto keep = size_t(i < 6 ? int64_t(file.size()) - 1 - i * 7 : random.below(int64_t(file.size())));
        const Case at("cut to " + std::to_string(keep) + " of " + std::to_string(file.size()) + " bytes");
        srpss_audio::Reason reason;
        const auto track = openTrack(Bytes(file.begin(), file.begin() + ptrdiff_t(keep)), reason);
        if (!track) {
            CHECK(reason.failed() && !reason.text.empty());
            continue;
        }
        const Bytes got = readOn(*track);
        checkBridged(*track, got, whole);
        CHECK(track->gaps().empty());
        if (got.size() < whole.size())
            CHECK(track->ending().fault == srpss_audio::Fault::CutShort || track->ending().fault == srpss_audio::Fault::Damaged);
    }
}

// The file with a few wrong bytes at many places behind `from`: never a wrong sample. `most`: the frames that one such place
// may cost; at the end of the file the song is over that much earlier and says why.
inline void proveDamage(const Bytes &file, const Bytes &whole, size_t from, int64_t most, const Leeway &leeway = {}, int places = 60)
{
    Random random(file.size() + 1);
    int noticed = 0;
    for (int i = 0; i < places; ++i) {
        Bytes broken = file;
        const size_t at = from + size_t(random.below(int64_t(file.size() - from)));
        for (size_t k = at; k < std::min(at + 1 + size_t(random.below(4)), broken.size()); ++k)
            broken[k] = uint8_t(broken[k] ^ (1 + random.below(255)));
        const Case where("damage at byte " + std::to_string(at));
        srpss_audio::Reason reason;
        const auto track = openTrack(broken, reason);
        if (!track) {
            CHECK(reason.failed() && !reason.text.empty());
            ++noticed;
            continue;
        }
        const Bytes got = readOn(*track);
        checkBridged(*track, got, whole, leeway);
        const std::vector<srpss_audio::Gap> gaps = track->gaps();
        const auto early = int64_t((whole.size() - got.size()) / track->format().frameBytes());
        CHECK(gaps.size() <= 1);
        CHECK(early == 0 || track->ending().failed());
        CHECK(early + (gaps.empty() ? 0 : gaps[0].frames) <= most);
        noticed += early > 0 || !gaps.empty();
        if (!gaps.empty() && gaps[0].exact && early == 0)
            proveGapsAgain(broken, got, whole, gaps, leeway);
    }
    CHECK(noticed > places / 2);
}

// Where a file's packets, blocks or pages begin, in its bytes and in its sound. The last one is the end of both.
struct Mark {
    size_t at = 0;
    int64_t frame = 0;
    int64_t lean = 0; // frames of sound behind it that cannot be unpacked without it
};

// The bytes [from, to) replaced by noise.
inline Bytes destroyed(Bytes file, size_t from, size_t to)
{
    Random random(from);
    for (size_t i = from; i < to; ++i)
        file[i] = uint8_t(random.next());
    return file;
}

// What can be done to one of the marked pieces of a file.
struct Ways {
    bool head = true;  // its first bytes are noise
    bool body = true;  // all but its first bytes
    bool gone = true;  // it is cut out of the file
    bool first = true; // all of this to the first one too: false when the file's description lies in it
    bool goneFirst = true; // false when a file without its first piece looks like one that never had it
    bool last = true;      // the last one too: false when nobody can know that there was one
    bool goneLast = true;
    // The piece that is damaged together with number 2: so far behind it that a jump behind the first gap ends before it.
    size_t other = 6;
};

// Single pieces of a file are damaged or missing: the gap is where they were and as long as they were, and everything behind
// it is in its place. `more`: frames that a codec may need behind the gap before it gives sound again.
inline void proveGaps(const Bytes &file, const Bytes &whole, const std::vector<Mark> &marks, const Ways &ways = {}, int64_t more = 0,
                      const Leeway &leeway = {})
{
    CHECK(marks.size() > 9);
    const char *const names[] = { "its head", "its body", "it is gone" };
    const size_t last = marks.size() - 2;
    for (int way = 0; way < 3; ++way) {
        if (!(way == 0 ? ways.head : way == 1 ? ways.body : ways.gone))
            continue;
        for (const std::vector<size_t> &pieces : std::vector<std::vector<size_t>> { { 3 }, { 2, ways.other }, { 0 }, { last } }) {
            const Case at("piece " + std::to_string(pieces[0]) + (pieces.size() > 1 ? " and another" : "") + ", " + names[way]);
            if ((pieces[0] == 0 && (!ways.first || (way == 2 && !ways.goneFirst)))
                || (pieces[0] == last && (!ways.last || (way == 2 && !ways.goneLast))))
                continue;
            Bytes broken = file;
            for (size_t i = pieces.size(); i-- > 0;) {
                const size_t from = marks[pieces[i]].at, to = marks[pieces[i] + 1].at, some = std::min<size_t>(40, (to - from) / 2);
                if (way == 2)
                    broken.erase(broken.begin() + ptrdiff_t(from), broken.begin() + ptrdiff_t(to));
                else
                    broken = destroyed(broken, way == 0 ? from : from + some, way == 0 ? from + 8 : to);
            }
            srpss_audio::Reason reason;
            const auto track = openTrack(broken, reason);
            if (!track)
                fail("open", 0, reason.text);
            const Bytes got = readOn(*track);
            checkBridged(*track, got, whole, leeway);
            const std::vector<srpss_audio::Gap> gaps = track->gaps();
            const size_t frame = track->format().frameBytes();
            if (pieces[0] == last) {
                CHECK_SAME(int64_t(got.size() / frame), marks[last].frame);
                CHECK(track->ending().failed() && gaps.empty());
                continue;
            }
            CHECK(!track->ending().failed());
            CHECK_SAME(got.size(), whole.size());
            CHECK_SAME(gaps.size(), pieces.size());
            for (size_t i = 0; i < pieces.size(); ++i) {
                const Mark &piece = marks[pieces[i]];
                const int64_t begins = std::max<int64_t>(piece.frame, 0), ends = marks[pieces[i] + 1].frame + piece.lean;
                const Case one("gap of " + std::to_string(gaps[i].frames) + " at " + std::to_string(gaps[i].frame) + ", lost was "
                               + std::to_string(begins) + " to " + std::to_string(ends));
                CHECK(gaps[i].exact);
                CHECK_SAME(gaps[i].frame, begins);
                CHECK(gaps[i].frames >= ends - begins && gaps[i].frames <= ends - begins + more);
            }
            proveGapsAgain(broken, got, whole, gaps, leeway);
        }
    }
}

// More than four seconds of the file are noise: it plays on behind them. More than eight, or all the rest: the song is over
// where the noise begins, and nothing of it is played as silence.
inline void proveLimit(const Bytes &file, const Bytes &whole, const std::vector<Mark> &marks, const Leeway &leeway = {})
{
    srpss_audio::Reason reason;
    const int64_t rate = openTrack(file, reason)->format().rate;
    const auto markBehind = [&marks](int64_t frame) {
        return std::find_if(marks.begin(), marks.end() - 1, [frame](const Mark &mark) { return mark.frame >= frame; });
    };
    const auto from = markBehind(3 * rate), four = markBehind(from->frame + 4 * rate), eight = markBehind(from->frame + 8 * rate);
    CHECK(four->frame - from->frame < rate * 19 / 4 && eight->frame < marks.back().frame);
    for (const size_t to : { four->at, eight->at, marks.back().at }) {
        const Case at(to == four->at ? "four seconds" : to == eight->at ? "eight seconds" : "all the rest");
        const auto track = openTrack(destroyed(file, from->at, to), reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        checkBridged(*track, got, whole, leeway);
        if (to == four->at) {
            CHECK(!track->ending().failed());
            CHECK_SAME(got.size(), whole.size());
            CHECK_SAME(track->gaps().size(), size_t(1));
            CHECK_SAME(track->gaps()[0].frame, from->frame);
            CHECK(track->gaps()[0].frames >= four->frame - from->frame);
        } else {
            CHECK_SAME(int64_t(got.size() / track->format().frameBytes()), from->frame);
            CHECK(track->ending().fault == srpss_audio::Fault::Damaged);
            CHECK(track->gaps().empty());
        }
    }
}

// So many rounds of chance, but no more once they have taken `most` seconds. Each has numbers of its own, so that a failure
// names all that it takes to do this one alone again.
template <typename Round>
int rounds(uint64_t salt, int count, const Round &round, double most = effort() > 100 ? 30 : 4)
{
    const auto began = std::chrono::steady_clock::now();
    const int first = std::max(onlyRound(), 0), end = onlyRound() < 0 ? count : first + 1;
    int done = 0;
    for (int i = first; i < end; ++i, ++done) {
        if (std::chrono::steady_clock::now() - began > std::chrono::duration<double>(most)) {
            note(std::to_string(done) + " rounds instead of " + std::to_string(count) + ", for want of time");
            break;
        }
        const Case at("--seed " + wordOfRun() + " --round " + std::to_string(i));
        Random random = numbersOf(wordOfRun(), i, salt);
        round(random, i);
    }
    return done;
}

// What a damaged file may cost whoever plays it. Memory is what the core asks for by itself. The memory-checked build does
// not count it: there the checker has a limit, for the libraries too.
struct Limits {
    double seconds = effort() > 100 ? 60.0 : 10.0;
    size_t atOnce = 256 * 1024 * 1024;    // bytes in one piece. The longest packet there is has 80 MB
    size_t together = 1024 * 1024 * 1024; // bytes in all pieces that were asked for, also those given back since
    bool alike = false;                   // asks too whether a jump gives the sound that was there before (unlike)
    int64_t behindJump = 0;               // frames that are played behind each jump, if fewer than from the beginning
};

// Whether a stretch of a track's sound, from frame `first` of it on, is louder than the core allows: 16 times full scale in a
// lossy format. Where a file holds floats as they are, a few that no sound comes near stay in it, for the mixer to make them
// silent, but each has to be told. Monkey's Audio has a checksum of them: there they are what went in, and are not told.
inline std::string tooLoud(const srpss_audio::Track &track, const Bytes &sound, int64_t first)
{
    using srpss_audio::CodecId;
    const srpss_audio::Format &format = track.format();
    const CodecId codec = track.codec();
    if ((format.type != srpss_audio::SampleType::F32 && format.type != srpss_audio::SampleType::F64) || codec == CodecId::Ape)
        return {};
    const bool isLossy = codec == CodecId::Mp3 || codec == CodecId::Opus || codec == CodecId::Vorbis || codec == CodecId::Aac;
    const std::vector<srpss_audio::Gap> &gaps = track.gaps();
    for (size_t i = 0; i < sound.size() / srpss_audio::sampleBytes(format.type); ++i) {
        const double value = valueAt(sound, format.type, i);
        if (std::abs(value) <= (isLossy ? 16.0 : 256.0))
            continue;
        const int64_t frame = first + int64_t(i / format.channels);
        if (isLossy || std::none_of(gaps.begin(), gaps.end(), [frame](const srpss_audio::Gap &gap) {
                return frame >= gap.frame && frame < gap.frame + gap.frames;
            }))
            return "frame " + std::to_string(frame) + " is " + std::to_string(value) + " times full scale";
    }
    return {};
}

// Whether the sound behind a jump to `first` is another one than a straight reading had there. Only a file without a gap has
// to give the same: what fades beside one depends on the way to it. Opus is not asked, for its decoder never quite forgets
// what came before (opus_test.cpp says how much of that is left).
inline std::string unlike(const srpss_audio::Track &track, const Bytes &straight, bool isAll, const Bytes &got, int64_t first)
{
    if (track.codec() == srpss_audio::CodecId::Opus || !track.gaps().empty() || track.ending().failed())
        return {};
    const size_t frame = track.format().frameBytes(), from = std::min(size_t(first) * frame, straight.size());
    const size_t n = std::min(straight.size() - from, got.size());
    const auto other = std::mismatch(got.begin(), got.begin() + ptrdiff_t(n), straight.begin() + ptrdiff_t(from)).first;
    if (const auto at = size_t(other - got.begin()); at < n)
        return "behind a jump to frame " + std::to_string(first) + " frame " + std::to_string(size_t(first) + at / frame) + " is another one";
    if (isAll && got.size() > n)
        return "behind a jump to frame " + std::to_string(first) + " the song is longer than before";
    if (track.ended() && from + n < straight.size())
        return "behind a jump to frame " + std::to_string(first) + " the song is shorter than before";
    return {};
}

// What came of one file that may be damaged in any way.
struct Trial {
    std::string wrong; // what no file may do, in words. Empty: nothing
    bool opened = false;
    Bytes sound;
    double seconds = 0;
    size_t atOnce = 0, together = 0;
};

// Opens a file, plays it, and plays on after each of four jumps, up to so many frames each time. Nothing is expected of the
// sound but that it is not far too loud. It must come to an end, soon and without much memory, and say why it is refused.
inline Trial endure(std::unique_ptr<srpss_audio::Reader> file, const std::array<int64_t, 4> &places, int64_t mostFrames,
                    const Limits &limits = {})
{
    using namespace srpss_audio;
    Trial trial;
    const auto began = std::chrono::steady_clock::now();
    watch::largest = 0;
    const size_t before = watch::taken;
    Reason reason;
    if (const auto track = Track::open(std::make_unique<Stoppable>(std::move(file), Reading { kNoStop }), reason)) {
        trial.opened = true;
        Bytes straight;
        bool isAll = false;
        for (size_t jump = 0; jump <= places.size(); ++jump) {
            const int64_t first = track->position();
            const Bytes got = readOn(*track, jump, jump && limits.behindJump ? limits.behindJump : mostFrames);
            if (trial.wrong.empty())
                trial.wrong = tooLoud(*track, got, first);
            if (jump == 0 && limits.alike)
                straight = got, isAll = track->ended() && !track->ending().failed();
            else if (limits.alike && trial.wrong.empty())
                trial.wrong = unlike(*track, straight, isAll, got, first);
            trial.sound.insert(trial.sound.end(), got.begin(), got.end());
            if (jump < places.size())
                track->seek(places[jump]);
        }
    } else if (!reason.failed() || reason.text.empty()) {
        trial.wrong = "it is refused without a reason";
    }
    trial.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count();
    trial.atOnce = watch::largest;
    trial.together = watch::taken - before;
    if (!trial.wrong.empty())
        return trial;
    if (trial.seconds > limits.seconds)
        trial.wrong = "it took " + std::to_string(trial.seconds) + " s";
    else if (trial.atOnce > limits.atOnce)
        trial.wrong = "it asked for " + std::to_string(trial.atOnce) + " bytes at once";
    else if (trial.together > limits.together)
        trial.wrong = "it asked for " + std::to_string(trial.together) + " bytes in many pieces";
    return trial;
}

// Up to twelve places of a file are damaged in one way: bytes of chance, bytes that are full or empty, pieces cut out, pieces
// put in once more. Every second one is near the beginning, where a file describes itself. Mostly there are few of them, for
// what is damaged everywhere is refused at once.
inline Bytes harmed(Bytes file, Random &random)
{
    const int64_t kind = random.below(4);
    for (int64_t left = 1 + random.below(1 + random.below(12)); left > 0 && !file.empty(); --left) {
        const auto size = int64_t(file.size());
        const int64_t at = random.below(random.below(2) ? std::min<int64_t>(size, 600) : size);
        const int64_t n = std::min(random.below(400), size - at);
        if (kind == 0) {
            file[size_t(at)] = uint8_t(random.next());
        } else if (kind == 1) {
            file[size_t(at)] = uint8_t(random.below(2) ? 0xFF : 0);
        } else if (kind == 2) {
            file.erase(file.begin() + at, file.begin() + at + n);
        } else {
            const Bytes piece(file.begin() + at, file.begin() + at + n);
            file.insert(file.begin() + random.below(size), piece.begin(), piece.end());
        }
    }
    return file;
}

// A good file goes into the folder of its codec, as something for the search that learns to begin with (search/main.cpp).
inline void keepStart(const Bytes &file)
{
    static constexpr const char *kFolders[] = { "pcm", "flac", "mp3", "opus", "vorbis", "alac", "wavpack", "aac", "ape" };
    srpss_audio::Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    const auto part = uint16_t(std::clamp<int64_t>(track->frames() / 4, 0, 16000));
    const Bytes input = Input::packed(file, { uint16_t(2 * part), uint16_t(3 * part + 1), 1, part }, 0);
    const std::string name = startsFolder() + "/" + kFolders[size_t(track->codec())] + "/" + std::to_string(seedOf({ file.begin(), file.end() }));
    std::ofstream out(name, std::ios::binary);
    out.write(reinterpret_cast<const char *>(input.data()), std::streamsize(input.size()));
    if (!out.flush())
        fail(name.c_str(), 0, "it cannot be written");
}

// Files damaged by chance, others in each run, and each within the limits; the memory-checked build stops at the first access
// outside its memory. `mend` makes a container's checksums right again in every second file, so that the damage gets through
// to what lies behind them. (Monkey's Audio has one of the finished sound: everything has seen the damage by then.) Of every
// tenth file the drive does not give all: for ever, or once, and then nothing of it may be heard.
inline void survive(const Bytes &file, int64_t mostFrames, void (*mend)(Bytes &) = nullptr)
{
    if (!startsFolder().empty())
        return keepStart(file);
    const Trial good = endure(std::make_unique<MemoryReader>(file), {}, mostFrames);
    CHECK(good.wrong.empty() && good.opened && !good.sound.empty()); // or damage would prove nothing
    Trial most;
    int opened = 0;
    const auto play = [&](const Bytes &broken, const std::shared_ptr<Drive> &drive, const std::array<int64_t, 4> &places) {
        const Trial trial = endure(std::make_unique<TiredReader>(broken, drive), places, mostFrames);
        if (!trial.wrong.empty())
            fail("a damaged file", 0, trial.wrong);
        most.opened = trial.opened;
        most.seconds = std::max(most.seconds, trial.seconds);
        most.atOnce = std::max(most.atOnce, trial.atOnce);
        most.together = std::max(most.together, trial.together);
        return trial.sound;
    };
    const int done = rounds(file.size(), std::max(effort(), 200), [&](Random &random, int i) { // one takes about a millisecond
        Bytes broken = harmed(file, random);
        if (mend && i % 2)
            mend(broken);
        std::array<int64_t, 4> places {};
        for (int64_t &place : places)
            place = random.below(mostFrames);
        const auto drive = std::make_shared<Drive>();
        if (i % 10 == 9) {
            drive->lost = uint64_t(random.below(int64_t(broken.size())));
            drive->spared = int(random.below(6)); // the first look at so small a file reads all of it, and nothing is heard of that
            drive->isGone = random.below(2) == 0;
            drive->misses = drive->isGone ? INT_MAX : 1;
        }
        const Bytes heard = play(broken, drive, places);
        opened += most.opened;
        if (drive->misses == 0 && drive->tried.load() > 0)
            CHECK(heard == play(broken, std::make_shared<Drive>(), places));
    });
    note(std::to_string(done) + " files, " + std::to_string(opened) + " opened, at most " + std::to_string(int(most.seconds * 1000)) + " ms, "
         + std::to_string(most.atOnce >> 10) + " KB at once, " + std::to_string(most.together >> 10) + " KB together");
}

// A plain WAV file; pcm_test.cpp has every kind of them.
inline Bytes makeWav(const Sound &sound)
{
    const uint32_t width = (sound.bits + 7) / 8, frame = width * sound.channels, size = uint32_t(sound.samples.size()) * width;
    Writer out;
    out.text("RIFF").le(36 + size, 4).text("WAVEfmt ").le(16, 4).le(1, 2).le(sound.channels, 2);
    out.le(sound.rate, 4).le(uint64_t(sound.rate) * frame, 4).le(frame, 2).le(width * 8, 2).text("data").le(size, 4);
    for (const int32_t sample : sound.samples)
        out.le((uint64_t(uint32_t(sample)) << (width * 8 - sound.bits)) ^ (width == 1 ? 0x80u : 0u), int(width));
    return out.data;
}

// A FLAC file and where its frames are.
Bytes makeFlac(const Sound &sound, std::vector<Mark> &marks);
// Sounds of any rates, channels and widths as one stream whose frames are counted through. All but the last are as long as a
// number of whole frames, of 4096.
Bytes makeChangingFlac(const std::vector<Sound> &sounds);

// Every kind of file the tests can write, for what has to hold for all of them: each format's own tests add theirs.
struct FileKind {
    std::string name;
    Bytes (*make)(const Sound &sound, const std::vector<std::string> &notes); // the notes (tags.h) as this format keeps them
    bool exact = true; // every number comes back
};
inline std::vector<FileKind> &fileKinds()
{
    static std::vector<FileKind> kinds;
    return kinds;
}
struct AddFileKind {
    explicit AddFileKind(const FileKind &kind) { fileKinds().push_back(kind); }
};

} // namespace test
