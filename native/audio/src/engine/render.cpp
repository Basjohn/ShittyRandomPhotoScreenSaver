#include "render.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "../base/watch.h"

namespace srpss_audio {

namespace {

constexpr int64_t kFadeMs = 30;     // around play and pause
constexpr int64_t kEdgeMs = 10;     // from silence, where the sound had to break off
constexpr int64_t kIdleSeconds = 3; // of standing before the output may be let go

} // namespace

Render::Render(Output &output, Bell &mixer, Bell &control)
    : output_(output), mixer_(mixer), control_(control), thread_([this] { run(); })
{
}

void Render::end()
{
    if (!thread_.joinable())
        return;
    quit_.store(true);
    output_.wake();
    bell_.ring();
    thread_.join();
}

void Render::clear()
{
    playing_ = coming_ = nullptr;
    fade_ = {};
    position_.store(0);
    told_ = {};
    told_.stream = stream_;
    told_.rate = format_.rate;
    clock_.write(told_);
}

void Render::first(double level)
{
    volume_.store(level);
    level_.first(level);
}

void Render::volume(double level)
{
    if (level > volume_.load())
        raised_.store(output_.now()); // first: whoever sees the new level must not count the time before it
    volume_.store(level);
}

void Render::start(const Format &given, uint32_t stream)
{
    format_ = given;
    stream_ = stream;
    most_ = output_.most();
    held_ = output_.held();
    work_.assign(size_t(most_) * given.channels, 0.0);
    dithered_.assign(most_, 0);
    bytes_.assign(size_t(most_) * given.frameBytes(), 0);
    delivered_ = stood_ = owed_ = 0;
    standing_ = resumes_ = true;
    drained_.store(true);
    // Nothing of this stream has been heard: it stands where the sound will go on.
    const int64_t position = position_.load();
    told_ = { stream, given.rate, 0.0, position, 0, position, position, fade_ };
    clock_.write(told_);
    level_.rate(given.rate);
    // Without a stream time has passed as well, and for a louder volume since it was asked for: that is why it is read first.
    const double volume = volume_.load() * output_.loudest();
    const int64_t passed = output_.now() - std::max(parkedAt_, raised_.load());
    level_.rest(volume, double(std::max<int64_t>(passed, 0)) * 1e-9, true);
    idle_.store(false);
    asked_.fetch_add(1);
    streaming_.store(true);
    bell_.ring();
}

void Render::want(Want wish)
{
    if (want_.exchange(wish) == wish || wish != Want::Halt)
        return; // the next period sees it
    asked_.fetch_add(1);
    output_.wake();
}

void Render::run()
{
    watch::role = watch::Role::Render;
    for (uint32_t heard = bell_.now();; heard = bell_.wait(heard)) {
        if (streaming_.load() && !quit_.load()) {
            output_.enter();
            while (streaming_.load() && !quit_.load())
                period();
            output_.leave();
        }
        if (quit_.load())
            break;
    }
    watch::role = watch::Role::Other; // what the system still frees when a thread ends is none of ours
}

void Render::refuse(Take *take)
{
    take->fate.store(Take::Fate::Refused); // from here on the mixer may free it
    mixer_.ring();
}

void Render::claim(int64_t position)
{
    Take *take = offered_.exchange(nullptr);
    if (!take)
        return;
    if (take->begins < position || (take->after && take->after != playing_)) {
        refuse(take);
        return;
    }
    if (coming_)
        refuse(coming_);
    coming_ = take;
}

void Render::begin(Take *take, int64_t position)
{
    if (playing_)
        playing_->fate.store(Take::Fate::Over);
    playing_ = take;
    take->fate.store(Take::Fate::Playing);
    if (take->fresh && standing_)
        fade_ = { fade_.to, fade_.to, position, 0 };
}

void Render::aim(double level, int64_t position)
{
    if (fade_.to == level)
        return;
    // Nothing is heard while it stands, so there is nothing to fade out. A track's very first frame is never faded in.
    const Take *next = coming_ && coming_->begins == position ? coming_ : playing_;
    const bool untouched = next && next->fresh && next->begins == position;
    const double from = standing_ && (level == 0.0 || untouched) ? level : fade_.level(position);
    const double full = double(kFadeMs * format_.rate / 1000);
    fade_ = { from, level, position, int64_t(std::lround(std::abs(level - from) * full)) };
}

void Render::park(uint32_t asked)
{
    parkedAt_ = output_.now();
    still_.store(true);
    drained_.store(true);
    answered_.store(asked);
    streaming_.store(false);
    control_.ring();
}

// The output takes no more. What it held was never heard: the clock stands at the last frame that was.
void Render::breakOff()
{
    const int64_t position = position_.load();
    if (!standing_ || owed_ > 0) {
        const Moment heard = output_.heard(delivered_);
        const int64_t last = told_.frame + heard.frame - toldAt_, most = std::min(told_.until, position);
        told_.until = std::clamp(last, std::min(told_.since, most), most);
    }
    told_.pace = told_.lasting = 0.0;
    told_.frame = told_.until;
    clock_.write(told_);
    fade_ = { 0.0, 0.0, position, 0 };
    standing_ = true;
}

void Render::period()
{
    const uint32_t asked = asked_.load();
    if (want_.load() == Want::Halt && standing_ && owed_ == 0) {
        park(asked);
        return;
    }
    answered_.store(asked);
    const uint32_t wanted = output_.wait();
    if (wanted == 0)
        return;
    if (wanted == Output::kOver) {
        breakOff();
        park(asked);
        return;
    }
    const uint32_t count = std::min(wanted, most_);
    periods_.fetch_add(1, std::memory_order_relaxed);

    const int64_t first = position_.load();
    int64_t position = first;
    claim(position);
    aim(want_.load() == Want::Play && !paused_.load() ? 1.0 : 0.0, position);

    const bool muted = muted_.load(); // first: whoever makes it softer and then takes the mute off is never heard at the level before
    const double loudest = output_.loudest(), volume = volume_.load() * loudest;
    const bool silent = muted || loudest < 1.0; // where care is asked for, it always starts from silence
    if (standing_)
        level_.rest(volume, 0.0, silent); // nobody hears it
    uint32_t done = 0;
    bool late = false, pure = true;
    while (done < count) {
        if (coming_ && coming_->begins == position && !(coming_->after && position >= silentFrom())) {
            begin(coming_, position);
            coming_ = nullptr;
        }
        const int64_t end = stop(playing_);
        if (position >= end) {
            // It stands. A take that fades over from the sound before would bring that sound back when it goes on: the
            // mixer makes another, from silence.
            if (coming_)
                refuse(coming_);
            coming_ = nullptr;
            break;
        }
        const int64_t ready = playing_->released.load() - position;
        if (ready <= 0) {
            late = true;
            late_.fetch_add(count - done);
            break;
        }
        int64_t n = std::min({ int64_t(count - done), end - position, ready, playing_->run(position) });
        if (coming_)
            n = std::min(n, coming_->begins - position);
        const double *from = playing_->at(position);
        const uint8_t *depth = playing_->depth(position);
        const float *quieter = playing_->quieter(position);
        double *to = work_.data() + size_t(done) * format_.channels;
        const bool untouched = position >= fade_.begins + fade_.frames && fade_.to == 1.0 && !muted && full() && level_.rests(1.0);
        if (untouched) {
            std::memcpy(to, from, size_t(n) * format_.channels * sizeof(double));
            for (int64_t i = 0; i < n; ++i)
                dithered_[done + size_t(i)] = !holds(depth[i]);
        } else {
            for (int64_t i = 0; i < n; ++i) {
                // What the speakers' wishes took of the loudness comes back as far as the volume has room, and no further:
                // the take is within full scale, and nothing here makes it louder than it is.
                const double level = fade_.level(position + i) * std::min(level_.next(volume, muted) * double(quieter[i]), loudest);
                for (uint32_t c = 0; c < format_.channels; ++c)
                    *to++ = *from++ * level;
                dithered_[done + size_t(i)] = level != 0.0 && (level != 1.0 || !holds(depth[i]));
            }
        }
        pure = pure && untouched && std::none_of(&dithered_[done], &dithered_[done] + n, [](uint8_t is) { return is != 0; });
        position += n;
        done += uint32_t(n);
        standing_ = false;
    }
    standing_ = done < count && !late;
    if (standing_)
        level_.rest(volume, double(count - done) / double(format_.rate), silent);
    if (late && (done > 0 || !resumes_)) // it has broken off in the middle of a wave. It comes back out of silence, if at all
        fade_ = { 0.0, fade_.to, position, int64_t(std::lround(fade_.to * double(kEdgeMs * format_.rate / 1000))) };
    std::fill(work_.begin() + ptrdiff_t(size_t(done) * format_.channels),
              work_.begin() + ptrdiff_t(size_t(count) * format_.channels), 0.0);
    std::fill(dithered_.begin() + ptrdiff_t(done), dithered_.begin() + ptrdiff_t(count), uint8_t(0));
    convert(count);
    if (done > 0) {
        alike_ = pure == pure_.load() ? alike_ + done : 0;
        pure_.store(pure);
        if (alike_ >= format_.rate && alike_ - done < format_.rate)
            control_.ring(); // the limiter can change it with every frame: only what lasts is worth telling
        const Moment heard = output_.heard(delivered_);
        told_ = { stream_, format_.rate, heard.pace, first + heard.frame - delivered_, heard.time + later_.load(), resumes_ ? first : told_.since,
                  stop(coming_ ? coming_ : playing_), fade_, heard.lasting };
        toldAt_ = heard.frame;
    } else {
        told_.until = position; // it stands, and the end of it may still be on its way to the ear
    }
    clock_.write(told_);
    if (known_.misleads(told_)) {
        known_ = told_.kept();
        control_.ring(); // so that whoever computes from the old one is told
    }
    resumes_ = done < count;
    owed_ = std::max<int64_t>((done > 0 ? held_ : owed_) - (count - done), 0);
    delivered_ += count;
    position_.store(position);
    still_.store(standing_);
    drained_.store(standing_ && owed_ == 0);
    stood_ = standing_ ? stood_ + count - done : 0;
    if (const bool idle = stood_ >= kIdleSeconds * format_.rate; idle != idle_.load()) {
        idle_.store(idle);
        control_.ring();
    }
    if (playing_ && position == playing_->ends.load() && over_.load() != playing_->number) {
        last_.store(playing_->last.load());
        over_.store(playing_->number);
        control_.ring();
    }
    mixer_.ring();
    output_.give(bytes_.data(), count); // the last thing: whoever waited for these frames finds everything above done
}

// Whether the output can hold a frame's numbers as they are.
bool Render::holds(uint8_t depth) const
{
    switch (format_.type) {
    case SampleType::S16:
    case SampleType::S32: return depth <= format_.bits;
    case SampleType::F32: return depth <= 25 || depth == kSingle;
    case SampleType::F64: break;
    }
    return depth != kAltered;
}

// From the mixer's numbers to the output's. A number that came from a file of this depth goes back to exactly itself. One
// that lies between two steps is rounded with dither, here and nowhere before. A 32 bit float rounds 150 dB below the
// sound itself, however quiet that is: it needs none.
void Render::convert(uint32_t frames)
{
    const size_t count = size_t(frames) * format_.channels;
    double *const from = work_.data();
    for (size_t i = 0; i < count; ++i)
        if (std::isnan(from[i])) // nothing is known to make one. A whole number would make full scale of it
            from[i] = 0.0;
    if (format_.type == SampleType::F64) {
        std::memcpy(bytes_.data(), from, count * sizeof(double));
    } else if (format_.type == SampleType::F32) {
        auto *to = reinterpret_cast<float *>(bytes_.data());
        for (size_t i = 0; i < count; ++i)
            to[i] = float(from[i]);
    } else {
        const uint32_t stored = sampleBytes(format_.type) * 8, unused = stored - format_.bits;
        const double scale = std::ldexp(1.0, int(format_.bits) - 1);
        const auto whole = [&](size_t i) {
            const double sample = from[i] * scale + (dithered_[i / format_.channels] ? dither_.next() : 0.0);
            return int32_t(uint32_t(int32_t(std::nearbyint(std::clamp(sample, -scale, scale - 1.0)))) << unused);
        };
        if (format_.type == SampleType::S16) {
            auto *to = reinterpret_cast<int16_t *>(bytes_.data());
            for (size_t i = 0; i < count; ++i)
                to[i] = int16_t(whole(i));
        } else {
            auto *to = reinterpret_cast<int32_t *>(bytes_.data());
            for (size_t i = 0; i < count; ++i)
                to[i] = whole(i);
        }
    }
}

} // namespace srpss_audio
