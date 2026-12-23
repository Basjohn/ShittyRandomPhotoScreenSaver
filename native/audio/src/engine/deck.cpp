#include "deck.h"

#include <algorithm>
#include <cmath>
#include <exception>

namespace srpss_audio {

namespace {

constexpr size_t kStep = 4096; // frames unpacked at once
constexpr size_t kSeconds = 6; // of room: four ahead of the mixer and two behind it
constexpr size_t kMostBytes = 96 * 1024 * 1024; // so that a file with 32 channels at 768 kHz is only held for less long

constexpr double kMostLevel = 1e6; // full scale is 1. What is beyond this, or no number at all, is no sound

template <typename T>
void widen(const uint8_t *from, double *to, size_t count, double scale)
{
    const T *samples = reinterpret_cast<const T *>(from);
    for (size_t i = 0; i < count; ++i)
        to[i] = double(samples[i]) * scale;
}

// Floats can hold anything. One "not a number" would silence every filter behind it for good.
template <typename T>
void widenFloats(const uint8_t *from, double *to, size_t count)
{
    const T *samples = reinterpret_cast<const T *>(from);
    for (size_t i = 0; i < count; ++i)
        to[i] = std::abs(double(samples[i])) <= kMostLevel ? double(samples[i]) : 0.0;
}

std::atomic<uint64_t> decks { 0 };

} // namespace

Deck::Deck(std::shared_ptr<Song> song, uint64_t part, Bell &mixer, Bell &control)
    : song_(std::move(song)), part_(part), serial_(++decks), mixer_(mixer), control_(control), thread_([this] { run(); })
{
}

Deck::~Deck()
{
    retire();
    thread_.join();
}

void Deck::retire()
{
    {
        std::lock_guard lock(mutex_);
        if (quit_)
            return;
        quit_ = true;
    }
    bell_.ring();
}

Deck::Stage Deck::stage(Reason &reason)
{
    std::lock_guard lock(mutex_);
    if (stage_ == Stage::Failed)
        reason = ending_;
    return stage_;
}

int64_t Deck::frames()
{
    std::lock_guard lock(mutex_);
    return frames_;
}

bool Deck::ready()
{
    std::lock_guard lock(mutex_);
    return ready_;
}

Reason Deck::ending()
{
    std::lock_guard lock(mutex_);
    return ending_;
}

void Deck::seek(int64_t frame)
{
    {
        std::lock_guard lock(mutex_);
        const int64_t step = frame - next_;
        next_ = frame;
        if (step >= -int64_t(behind_) && step <= int64_t(held_)) {
            read_ = size_t(int64_t(read_ + capacity_) + step) % capacity_;
            held_ = size_t(int64_t(held_) - step);
            behind_ = size_t(int64_t(behind_) + step);
        } else {
            read_ = held_ = behind_ = 0;
            place_ = frame;
            ++turn_;
            ended_ = false;
            ending_ = {};
        }
    }
    bell_.ring();
}

int64_t Deck::place()
{
    std::lock_guard lock(mutex_);
    return next_;
}

int64_t Deck::waiting(bool &all)
{
    std::lock_guard lock(mutex_);
    all = ended_;
    return int64_t(held_);
}

int64_t Deck::mix(double *to, int64_t wanted)
{
    size_t from = 0, n = 0;
    {
        std::lock_guard lock(mutex_);
        n = std::min({ size_t(wanted), held_, capacity_ - read_ });
        from = read_;
    }
    if (n == 0)
        return 0;
    const uint8_t *bytes = ring_.data() + from * format_.frameBytes();
    const size_t count = n * format_.channels;
    switch (format_.type) {
    case SampleType::S16: widen<int16_t>(bytes, to, count, 1.0 / 32768.0); break;
    case SampleType::S32: widen<int32_t>(bytes, to, count, 1.0 / 2147483648.0); break;
    case SampleType::F32: widenFloats<float>(bytes, to, count); break;
    case SampleType::F64: widenFloats<double>(bytes, to, count); break;
    }
    {
        std::lock_guard lock(mutex_);
        read_ = (read_ + n) % capacity_;
        held_ -= n;
        behind_ += n;
        next_ += int64_t(n);
    }
    bell_.ring();
    return int64_t(n);
}

void Deck::run()
{
    Reason reason;
    try {
        std::unique_ptr<Reader> reader = song_->opener()(reason);
        if (reader)
            track_ = Track::open(std::move(reader), reason, part_);
        if (track_) {
            codec_ = track_->codec();
            format_ = track_->format();
            loudness_ = track_->loudness();
            const size_t frame = format_.frameBytes();
            capacity_ = std::max<size_t>(std::min(kSeconds * format_.rate, kMostBytes / frame) / kStep, 3) * kStep;
            ahead_ = capacity_ - capacity_ / kStep / 3 * kStep;
            ring_.resize(capacity_ * frame);
            song_->learn(part_, *track_);
        }
    } catch (const std::exception &) {
        track_.reset();
        reason = noMemory();
    }
    {
        std::lock_guard lock(mutex_);
        stage_ = track_ ? Stage::Open : Stage::Failed;
        frames_ = track_ ? track_->frames() : -1;
        ending_ = track_ ? Reason {} : reason;
    }
    control_.ring();
    if (track_)
        unpack();
    gone_.store(true);
    control_.ring();
}

void Deck::unpack()
{
    for (uint32_t heard = bell_.now();; heard = bell_.wait(heard)) {
        for (bool busy = true; busy;) {
            int64_t place = -1;
            uint32_t turn = 0;
            size_t to = 0;
            bool room = false;
            {
                std::lock_guard lock(mutex_);
                if (quit_)
                    return;
                std::swap(place, place_);
                turn = turn_;
                to = (read_ + held_) % capacity_;
                room = !ended_ && ahead_ - std::min(held_, ahead_) >= kStep;
                if (room) // what is unpacked now takes the place of the oldest
                    behind_ = std::min(behind_, capacity_ - held_ - kStep);
            }
            size_t got = 0;
            bool ended = false, isNews = false;
            Reason ending;
            try {
                if (place >= 0)
                    track_->seek(place);
                if (!room) {
                    // Everything wanted is unpacked: a quiet moment to bring more of the packed file into memory, or to see
                    // how long the rest of the song is.
                    busy = track_->readAhead();
                    if (!busy && song_->explore()) {
                        busy = true;
                        control_.ring();
                    }
                    continue;
                }
                if (track_->prepare(kStep))
                    continue; // a long packet: a jump or the end need not wait until all of it is unpacked
                // Writing goes in whole steps, so a step never wraps around the ring's end.
                got = track_->read(ring_.data() + to * format_.frameBytes(), kStep);
                ended = track_->ended();
                ending = track_->ending();
                isNews = song_->learn(part_, *track_); // before the end is told: what follows may be a further part
            } catch (const std::exception &) {
                ended = true;
                ending = noMemory();
            }
            bool isReady = false;
            {
                std::lock_guard lock(mutex_);
                if (turn == turn_) {
                    held_ += got;
                    ended_ = ended;
                    ending_ = ending;
                }
                frames_ = track_->frames();
                isReady = !ready_ && (ended_ || held_ >= format_.rate / 10);
                ready_ = ready_ || isReady;
            }
            mixer_.ring();
            if (isReady || isNews)
                control_.ring();
        }
    }
}

} // namespace srpss_audio
