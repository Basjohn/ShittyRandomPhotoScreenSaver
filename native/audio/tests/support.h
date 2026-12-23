#pragma once

#include <algorithm>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "../src/io/reader.h"
#include "../src/track.h"
#include "harness.h"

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
        data.insert(data.end(), value.begin(), value.end());
        return *this;
    }
    Writer &bytes(const Bytes &value)
    {
        data.insert(data.end(), value.begin(), value.end());
        return *this;
    }
};

class MemoryReader final : public srpss_audio::Reader {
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

inline std::unique_ptr<srpss_audio::Track> openTrack(Bytes file, srpss_audio::Reason &reason)
{
    return srpss_audio::Track::open(std::make_unique<MemoryReader>(std::move(file)), reason);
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

// A lossless file: every sample, the length, the format and every jump.
inline void proveExact(const Bytes &file, const srpss_audio::Format &format, const Bytes &wanted, bool lengthKnown = true)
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
    CHECK_SAME(track->frames(), lengthKnown ? int64_t(wanted.size() / frame) : int64_t(-1));
    checkBytes(readOn(*track), wanted, frame, "the whole track");
    CHECK(!track->ending().failed());
    CHECK_SAME(track->frames(), int64_t(wanted.size() / frame));
    proveJumps(file, wanted);
}

// The file cut off at many places: what was there is played exactly, and the track says that something is missing.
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
        const size_t frame = track->format().frameBytes();
        const Bytes got = readOn(*track);
        CHECK(got.size() <= whole.size());
        checkBytes(got, slice(whole, frame, 0, int64_t(got.size() / frame)), frame, "the part that was there");
        if (got.size() < whole.size())
            CHECK(track->ending().fault == srpss_audio::Fault::CutShort || track->ending().fault == srpss_audio::Fault::Damaged);
    }
}

// The file with a few wrong bytes at many places behind `from`: never a wrong sample. Either the damage is nowhere near
// the sound, or the sound up to it is exact and the track says why it ends.
inline void proveDamage(const Bytes &file, const Bytes &whole, size_t from, int places = 60)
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
        const auto track = openTrack(std::move(broken), reason);
        if (!track) {
            CHECK(reason.failed() && !reason.text.empty());
            ++noticed;
            continue;
        }
        const size_t frame = track->format().frameBytes();
        const Bytes got = readOn(*track);
        checkBytes(got, slice(whole, frame, 0, int64_t(got.size() / frame)), frame, "the part before the damage");
        if (got.size() < whole.size()) {
            CHECK(track->ending().failed());
            ++noticed;
        }
    }
    CHECK(noticed > places / 2);
}

// Files damaged in every way at once. Nothing is expected of the sound; the track must come to an end, and the
// memory-checked build stops at the first access outside its memory. `mend` makes a container's checksums right again in
// every second file, so that the damage gets through to what lies behind them.
inline void survive(const Bytes &file, int64_t mostFrames, void (*mend)(Bytes &) = nullptr)
{
    Random random(file.size() + 2);
    for (int i = 0; i < effort(); ++i) {
        Bytes broken = file;
        const int64_t kind = random.below(4);
        for (int64_t k = 0; k <= random.below(12) && !broken.empty(); ++k) {
            const int64_t head = std::min<int64_t>(int64_t(broken.size()), 600);
            const int64_t at = random.below(random.below(2) ? head : int64_t(broken.size()));
            if (kind == 0) {
                broken[size_t(at)] = uint8_t(random.next());
            } else if (kind == 1) {
                broken[size_t(at)] = uint8_t(random.below(2) ? 0xFF : 0);
            } else if (kind == 2) {
                const int64_t n = std::min<int64_t>(random.below(400), int64_t(broken.size()) - at);
                broken.erase(broken.begin() + at, broken.begin() + at + n);
            } else {
                const int64_t n = std::min<int64_t>(random.below(400), int64_t(broken.size()) - at);
                const Bytes piece(broken.begin() + at, broken.begin() + at + n);
                broken.insert(broken.begin() + random.below(int64_t(broken.size())), piece.begin(), piece.end());
            }
        }
        if (mend && i % 2)
            mend(broken);
        const Case round("round " + std::to_string(i));
        srpss_audio::Reason reason;
        const auto track = openTrack(std::move(broken), reason);
        if (!track) {
            CHECK(reason.failed() && !reason.text.empty());
            continue;
        }
        for (int jump = 0; jump < 4; ++jump) {
            readOn(*track, uint64_t(jump), mostFrames);
            track->seek(random.below(mostFrames));
        }
        readOn(*track, 1, mostFrames);
    }
}

// Unpacked files; pcm_test.cpp has every kind of them.
Bytes makeWav(const Sound &sound);

} // namespace test
