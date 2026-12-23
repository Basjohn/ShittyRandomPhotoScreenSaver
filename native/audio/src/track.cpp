#include "track.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <type_traits>

namespace srpss_audio {

std::unique_ptr<Codec> makePcmCodec();
std::unique_ptr<Codec> makeFlacCodec();
std::unique_ptr<Codec> makeMp3Codec();
std::unique_ptr<Codec> makeOpusCodec();
std::unique_ptr<Codec> makeVorbisCodec();
std::unique_ptr<Codec> makeAlacCodec();
std::unique_ptr<Codec> makeWavPackCodec();
std::unique_ptr<Codec> makeAacCodec();

std::unique_ptr<Codec> makeCodec(CodecId id)
{
    switch (id) {
    case CodecId::Pcm: return makePcmCodec();
    case CodecId::Flac: return makeFlacCodec();
    case CodecId::Mp3: return makeMp3Codec();
    case CodecId::Opus: return makeOpusCodec();
    case CodecId::Vorbis: return makeVorbisCodec();
    case CodecId::Alac: return makeAlacCodec();
    case CodecId::WavPack: return makeWavPackCodec();
    case CodecId::Aac: return makeAacCodec();
    }
    return nullptr;
}

namespace {

constexpr size_t kMostGaps = 1000; // that are told: a file with more of them needs no longer list

// Frames at a level that moves in a straight line: step `first` of `edge`, then one step up or down with every frame.
template <typename T>
void scale(uint8_t *bytes, size_t frames, size_t channels, double first, double step, size_t edge)
{
    T *samples = reinterpret_cast<T *>(bytes);
    for (size_t i = 0; i < frames; ++i) {
        const double level = (first + step * double(i)) / double(edge + 1);
        for (size_t c = 0; c < channels; ++c, ++samples)
            if constexpr (std::is_integral_v<T>)
                *samples = T(std::llround(double(*samples) * level));
            else
                *samples = T(double(*samples) * level);
    }
}

void scale(const Format &format, uint8_t *bytes, size_t frames, double first, double step, size_t edge)
{
    switch (format.type) {
    case SampleType::S16: return scale<int16_t>(bytes, frames, format.channels, first, step, edge);
    case SampleType::S32: return scale<int32_t>(bytes, frames, format.channels, first, step, edge);
    case SampleType::F32: return scale<float>(bytes, frames, format.channels, first, step, edge);
    case SampleType::F64: return scale<double>(bytes, frames, format.channels, first, step, edge);
    }
}

} // namespace

std::unique_ptr<Track> Track::open(std::unique_ptr<Reader> reader, Reason &reason)
{
    auto track = std::unique_ptr<Track>(new Track(std::move(reader)));
    track->container_ = openContainer(*track->reader_, track->contents_, reason);
    if (!track->container_)
        return nullptr;
    do {
        track->codec_ = makeCodec(track->contents_.codec);
        reason = track->codec_ ? track->codec_->open(track->contents_) : unsupported("This kind of sound is not supported yet.");
    } while (reason.fault == Fault::Damaged && track->container_->another(track->contents_));
    if (!reason.failed())
        reason = track->container_->measure(*track->codec_, track->contents_);
    if (!reason.failed() && !track->contents_.format.usable())
        reason = unsupported("The file's rate or number of channels is not supported.");
    track->edge_ = track->contents_.format.rate / 100;
    return reason.failed() ? nullptr : std::move(track);
}

size_t Track::read(void *to, size_t wanted)
{
    auto *out = static_cast<uint8_t *>(to);
    const size_t frameBytes = contents_.format.frameBytes();
    size_t done = 0;
    while (done < wanted) {
        size_t part = std::min(wanted - done, closed_ ? ready_ : ready_ - std::min(ready_, edge_));
        if (part > 0) {
            std::memcpy(out + done * frameBytes, sound_.data() + at_ * frameBytes, part * frameBytes);
            at_ += part;
            ready_ -= part;
        } else if (silence_ > 0) {
            part = size_t(std::min(int64_t(wanted - done), silence_));
            std::memset(out + done * frameBytes, 0, part * frameBytes);
            silence_ -= int64_t(part);
        } else if (over_) {
            break;
        } else {
            advance();
        }
        position_ += int64_t(part);
        done += part;
    }
    return done;
}

void Track::seek(int64_t frame)
{
    position_ = std::max<int64_t>(frame, 0);
    if (contents_.frames >= 0)
        position_ = std::min(position_, contents_.frames);
    at_ = ready_ = rising_ = 0;
    silence_ = 0;
    closed_ = over_ = missed_ = guessed_ = false;
    ending_ = trouble_ = {};
    spent_ = 0;
    codec_->reset();
    if (Reason reason = container_->seek(contents_.delay + position_); reason.failed())
        finish(std::move(reason));
}

bool Track::readAhead()
{
    return reader_->readAhead();
}

// Unpacks packets until it is known what follows the sound that is ready.
void Track::advance()
{
    if (closed_) { // the silence is over
        closed_ = false;
        rising_ = edge_;
        append();
        return;
    }
    const int64_t wanted = contents_.delay + position_ + int64_t(ready_);
    const int64_t end = contents_.frames < 0 ? std::numeric_limits<int64_t>::max() : contents_.delay + contents_.frames;
    // No packing makes sound larger than this, so whoever has searched as far has searched far enough.
    const uint64_t reach = uint64_t(kMostLost) * contents_.format.rate * contents_.format.frameBytes() + 65536;
    if (wanted >= end)
        return finish(contents_.missing);
    for (;;) {
        Reason reason;
        const Step step = container_->next(packet_, reason);
        if (step == Step::End) {
            if (contents_.frames < 0 && reached_ >= 0) {
                contents_.frames = reached_;
                position_ = std::min(position_, reached_);
            }
            const bool all = position_ + int64_t(ready_) >= contents_.frames;
            return finish(trouble_.failed() ? trouble_ : all ? contents_.missing : cutShort());
        }
        if (step == Step::Packet) {
            packet_.fresh = packet_.fresh || missed_;
            guessed_ = guessed_ || packet_.guessed;
            reason = codec_->decode(packet_, block_);
            if (!reason.failed() && !block_.hollow && packet_.frames && block_.frames != packet_.frames)
                reason = damagedHere();
        }
        missed_ = reason.failed();
        if (missed_ || block_.hollow) {
            if (!trouble_.failed())
                trouble_ = missed_ ? reason : damagedHere();
            spent_ += packet_.data.size() + 64;
            if (reason.fault == Fault::CannotRead || spent_ >= reach || (missed_ && !container_->skip(reach - spent_)))
                return finish(reader_->failed() ? cannotRead() : trouble_);
            continue;
        }

        const int64_t first = packet_.frame, after = std::min(first + int64_t(block_.frames), end);
        reached_ = std::max<int64_t>(first + int64_t(block_.frames) - contents_.delay, 0);
        if (block_.frames == 0)
            continue;
        if (after > wanted) {
            const int64_t lost = std::max<int64_t>(first - wanted, 0);
            if (lost > kMostLost * int64_t(contents_.format.rate) || after <= first)
                return finish(trouble_.failed() ? trouble_ : damaged("A piece of the sound is missing here."));
            blockAt_ = uint32_t(std::max<int64_t>(wanted - first, 0));
            blockEnd_ = uint32_t(after - first);
            if (lost > 0 || (guessed_ && first == wanted)) {
                remember({ wanted - contents_.delay, lost, !guessed_ });
                fadeOut();
                silence_ = lost;
                closed_ = true;
            } else {
                append();
            }
        }
        // Good sound, wanted or only passed on the way to it: whatever was wrong lies behind.
        trouble_ = {};
        guessed_ = false;
        spent_ = 0;
        if (after > wanted)
            return;
    }
}

// Puts the wanted part of the block behind what is ready.
void Track::append()
{
    const size_t frameBytes = contents_.format.frameBytes(), count = blockEnd_ - blockAt_;
    const uint8_t *from = block_.bytes.data() + blockAt_ * frameBytes;
    sound_.erase(sound_.begin(), sound_.begin() + ptrdiff_t(at_ * frameBytes));
    sound_.resize(ready_ * frameBytes); // a jump has left something
    sound_.insert(sound_.end(), from, from + count * frameBytes);
    if (const size_t part = std::min(rising_, count); part > 0) {
        scale(contents_.format, sound_.data() + ready_ * frameBytes, part, double(edge_ - rising_ + 1), 1, edge_);
        rising_ -= part;
    }
    at_ = 0;
    ready_ += count;
}

// The sound that is ready ends in silence.
void Track::fadeOut()
{
    const size_t part = std::min(ready_, edge_);
    if (part > 0)
        scale(contents_.format, sound_.data() + (at_ + ready_ - part) * contents_.format.frameBytes(), part, double(part), -1, part);
}

// Sound that breaks off before its end fades out.
void Track::finish(Reason reason)
{
    if (reason.failed() && reason.fault != Fault::Unsupported)
        fadeOut();
    closed_ = over_ = true;
    ending_ = std::move(reason);
}

// A jump may find the same gap again, or only its rest.
void Track::remember(Gap gap)
{
    const auto known = std::lower_bound(gaps_.begin(), gaps_.end(), gap.frame,
                                        [](const Gap &one, int64_t frame) { return one.frame + one.frames < frame; });
    const int64_t end = gap.frame + gap.frames;
    if (known != gaps_.end() && known->frame <= end) {
        const int64_t begins = std::min(known->frame, gap.frame), ends = std::max(known->frame + known->frames, end);
        *known = { begins, ends - begins, known->exact && gap.exact };
    } else if (gaps_.size() < kMostGaps) {
        gaps_.insert(known, gap);
    }
}

} // namespace srpss_audio
