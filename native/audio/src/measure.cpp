#include "measure.h"

#include <algorithm>
#include <cmath>
#include <exception>
#include <memory>

#include <emmintrin.h>

#include "engine/song.h"
#include "sound/widen.h"

namespace srpss_audio {

namespace {

// Every part of a song is a track with a reader of its own. These all read through the one that is there, which still has
// what lies around the place where one part ends and the next begins.
class Shared final : public Reader {
public:
    explicit Shared(Reader &reader) : reader_(reader) { }
    uint64_t size() const override { return reader_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override { return reader_.read(at, to, n); }
    bool failed() const override { return reader_.failed(); }
    Reason trouble() const override { return reader_.trouble(); }
    bool canTry() const override { return reader_.canTry(); }
    bool again() override { return reader_.again(); }

private:
    Reader &reader_;
};

// The lowest and the highest value at each of so many places of a sound whose length nobody knows before its end. It is
// kept in more places than are wanted. Where they do not suffice, every two of them become one.
class Waveform {
public:
    explicit Waveform(size_t places) : places_(places) { }

    // What comes now begins at this frame of the song, and each of its own frames is as long as `length` of the song's.
    void begin(int64_t frame, double length)
    {
        begins_ = double(frame);
        length_ = length;
        fed_ = 0;
    }

    void feed(const double *frames, int64_t count, uint32_t channels)
    {
        while (count > 0) {
            const double place = begins_ + double(fed_) * length_;
            while (place >= size_ * double(kFiner * places_))
                halve();
            const auto index = size_t(place / size_);
            if (index >= all_.size())
                all_.resize(index + 1);
            const int64_t part = std::clamp<int64_t>(int64_t(std::ceil((double(index + 1) * size_ - place) / length_)), 1, count);
            all_[index] = joined(all_[index], spanOf(frames, size_t(part) * channels));
            frames += part * channels;
            count -= part;
            fed_ += part;
        }
    }

    // `frames`: of the whole song, by the count that the listener sees. A song that broke off is silent from there on.
    std::vector<int8_t> finish(int64_t frames, double peak) const
    {
        std::vector<int8_t> out(places_ * 2);
        const double each = double(frames) / double(places_) / size_;
        for (size_t place = 0; place < places_ && frames > 0 && peak > 0.0; ++place) {
            const auto from = size_t(double(place) * each), to = std::max(size_t(std::ceil(double(place + 1) * each)), from + 1);
            Span span;
            for (size_t i = from; i < std::min(to, all_.size()); ++i)
                span = joined(span, all_[i]);
            if (span.low <= span.high)
                out[place * 2] = numberOf(span.low / peak), out[place * 2 + 1] = numberOf(span.high / peak);
        }
        return out;
    }

private:
    static constexpr size_t kFiner = 16; // so that the edge of a place is never off by more than an eighth of it

    struct Span {
        double low = 1e300, high = -1e300;
    };
    static Span joined(const Span &one, const Span &two) { return { std::min(one.low, two.low), std::max(one.high, two.high) }; }
    static int8_t numberOf(double value) { return int8_t(std::lround(std::clamp(value, -1.0, 1.0) * 127.0)); }

    static Span spanOf(const double *numbers, size_t count)
    {
        __m128d low = _mm_set1_pd(numbers[0]), high = low;
        size_t i = count % 2;
        for (; i < count; i += 2) {
            const __m128d two = _mm_loadu_pd(numbers + i);
            low = _mm_min_pd(low, two), high = _mm_max_pd(high, two);
        }
        return { _mm_cvtsd_f64(_mm_min_sd(low, _mm_unpackhi_pd(low, low))), _mm_cvtsd_f64(_mm_max_sd(high, _mm_unpackhi_pd(high, high))) };
    }

    void halve()
    {
        const size_t half = (all_.size() + 1) / 2;
        for (size_t i = 0; i < half; ++i)
            all_[i] = 2 * i + 1 < all_.size() ? joined(all_[2 * i], all_[2 * i + 1]) : all_[2 * i];
        all_.resize(half);
        size_ *= 2.0;
    }

    const size_t places_;
    std::vector<Span> all_;
    double size_ = 1.0; // of every span, in the song's frames
    double begins_ = 0.0, length_ = 1.0;
    int64_t fed_ = 0;
};

constexpr size_t kFrames = size_t(Meter::kMostFed); // unpacked at once

// Everything of the song goes through this once.
bool walk(Song &song, const std::atomic<bool> &stop, Meter &meter, Waveform &waveform, Digest &packets)
{
    std::vector<uint8_t> bytes;
    std::vector<double> frames;
    uint64_t part = 0;
    do {
        Reason reason;
        const std::unique_ptr<Track> track = song.open(part, { stop }, reason);
        if (stop.load())
            return false; // whatever was found out since then may be wrong
        if (!track) {
            song.lose(part, std::move(reason));
            break;
        }
        track->digest(&packets);
        song.learn(part, *track);
        const Format format = track->format();
        meter.begin(format);
        waveform.begin(song.toSong(part, 0), double(song.format().rate) / format.rate);
        bytes.resize(kFrames * format.frameBytes());
        frames.resize(kFrames * format.channels);
        while (!track->ended()) {
            if (stop.load())
                return false;
            if (track->prepare(kFrames))
                continue;
            const size_t count = track->read(bytes.data(), kFrames);
            widen(format.type, bytes.data(), frames.data(), count * format.channels);
            meter.feed(frames.data(), int64_t(count));
            waveform.feed(frames.data(), int64_t(count), format.channels);
        }
        while (!stop.load() && track->skim()) { }
        if (stop.load())
            return false;
        song.learn(part, *track);
        if (track->ending().failed())
            song.note(track->ending());
        part = song.after(part);
    } while (part);
    return true;
}

} // namespace

std::optional<Measurement> measure(Reader &reader, size_t places, const std::atomic<bool> &stop)
{
    Song song(0, [&reader](Reason &) { return std::make_unique<Shared>(reader); });
    Meter meter;
    Waveform waveform(places);
    Digest packets;
    try {
        if (!walk(song, stop, meter, waveform, packets))
            return std::nullopt;
    } catch (const std::exception &) {
        song.note(noMemory());
    }
    meter.finish();
    const int64_t frames = std::max<int64_t>(song.frames(), 0);
    return Measurement { meter.loudness(), meter.counts(), meter.peak(), meter.mixture(), waveform.finish(frames, meter.peak()), meter.line(),
                         packets.finish(), frames, song.codec(), song.narrow(), song.format(), song.gaps(), song.trouble() };
}

} // namespace srpss_audio
