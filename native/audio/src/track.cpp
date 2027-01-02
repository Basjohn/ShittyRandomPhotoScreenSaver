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
std::unique_ptr<Codec> makeApeCodec();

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
    case CodecId::Ape: return makeApeCodec();
    }
    return nullptr;
}

namespace {

constexpr size_t kMostGaps = 1000; // that are told: a file with more of them needs no longer list

// How many times full scale a packet of a lossy format may reach. Loud music that was packed small comes to 2, but a right packet
// may go beyond 4: one of the MPEG vectors does, and a song whose gain was changed in the file. Far beyond that one wrong bit has
// made a packet thousands of times louder, and nobody shall hear that: it is damaged.
constexpr double kLoudest = 16;
// So many frames of a packet of stored floats may be no sound before the rest of it is not believed either. A wrong bit
// makes one of them, a lost sector of a disk some dozens.
constexpr size_t kMostWrong = 8;

// The frames of a block in which a float lies further from 0 than that, or is no number.
template <typename T>
std::vector<uint32_t> wrongFrames(const Block &block, uint32_t channels, double most)
{
    const T *frame = reinterpret_cast<const T *>(block.bytes.data());
    std::vector<uint32_t> found;
    for (uint32_t i = 0; i < block.frames; ++i, frame += channels)
        if (!std::all_of(frame, frame + channels, [most](T value) { return std::abs(double(value)) <= most; }))
            found.push_back(i);
    return found;
}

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

std::unique_ptr<Track> Track::open(std::unique_ptr<Reader> reader, Reason &reason, uint64_t part, TagListener *also, bool mayGuess)
{
    auto track = std::unique_ptr<Track>(new Track(std::move(reader)));
    track->contents_.mayGuess = mayGuess;
    track->container_ = openContainer(*track->reader_, part, track->contents_, reason, also);
    if (!track->container_) {
        reason = track->why(std::move(reason));
        return nullptr;
    }
    do {
        track->codec_ = makeCodec(track->contents_.codec);
        reason = track->codec_ ? track->codec_->open(track->contents_) : unsupported("This kind of sound is not supported yet.");
    } while (reason.fault == Fault::Damaged && track->container_->another(track->contents_));
    if (!reason.failed() && !track->contents_.format.usable()) // before anything is counted at that rate
        reason = unsupported("The file's rate or number of channels is not supported.");
    if (!reason.failed())
        reason = track->container_->measure(*track->codec_, track->contents_);
    reason = track->why(std::move(reason));
    track->bound();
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
    const int64_t before = position_;
    position_ = std::clamp<int64_t>(frame, 0, kFarthest);
    if (contents_.frames >= 0)
        position_ = std::min(position_, contents_.frames);
    // A long packet that was unpacked last is still there: a jump inside it costs nothing, and what comes behind it goes on.
    const int64_t place = int64_t(at_) + position_ - before;
    if (contents_.longest && (over_ || !closed_) && place >= 0 && size_t(place) >= clean_ && size_t(place) <= at_ + ready_) {
        ready_ = at_ + ready_ - size_t(place);
        at_ = size_t(place);
        return;
    }
    at_ = ready_ = rising_ = clean_ = 0;
    silence_ = 0;
    closed_ = over_ = missed_ = guessed_ = false;
    ending_ = trouble_ = {};
    spent_ = 0;
    wary_ = 0;
    rightFrom_ = kNowhere;
    reader_->anew();
    const int64_t wanted = contents_.delay + position_;
    if (taken_ && step_ == Step::Packet && wanted >= packet_.frame && wanted < packet_.frame + packet_.frames)
        return; // into the one that is begun
    taken_ = false;
    codec_->reset();
    if (Reason reason = container_->seek(wanted); reason.failed())
        finish(why(std::move(reason)));
}

bool Track::prepare(size_t wanted)
{
    if (!contents_.longest || closed_ || over_ || ready_ - std::min(ready_, edge_) >= wanted)
        return false; // or the block is still needed
    take();
    return step_ == Step::Packet && codec_->prepare(packet_, block_);
}

bool Track::readAhead()
{
    return reader_->readAhead() || prepare(std::numeric_limits<size_t>::max());
}

// Behind a damaged place a song goes on if good sound comes again within this many frames. A single lost packet never ends
// it, however long it is.
int64_t Track::mostLost() const
{
    return std::max(kMostLost * int64_t(contents_.format.rate), contents_.longest ? contents_.longest + contents_.format.rate : 0);
}

// The numbers in a file say anything, and only here does everyone learn a length.
void Track::bound()
{
    contents_.frames = std::min(contents_.frames, kFarthest);
}

// The next packet, unless it is already there.
void Track::take()
{
    if (taken_)
        return;
    taken_ = true;
    failure_ = {};
    step_ = container_->next(packet_, failure_);
    packet_.fresh = packet_.fresh || missed_;
    if (digest_ && step_ == Step::Packet)
        digest_->add(packet_.data.data(), packet_.data.size());
}

bool Track::skim()
{
    if (ending_.failed())
        return false;
    take();
    taken_ = false;
    return step_ == Step::Packet;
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
    const uint64_t reach = uint64_t(mostLost()) * contents_.format.frameBytes() + 65536;
    if (wanted >= end) {
        container_->correct(contents_);
        bound();
        return finish(contents_.missing.failed() ? contents_.missing : codec_->missing());
    }
    for (;;) {
        take();
        taken_ = false;
        Reason reason = std::move(failure_);
        if (step_ == Step::End) {
            container_->correct(contents_);
            if (contents_.frames < 0 && reached_ >= 0) {
                contents_.frames = reached_;
                position_ = std::min(position_, reached_);
            }
            bound();
            const bool all = position_ + int64_t(ready_) >= contents_.frames;
            if (!all && silentToTheEnd(wanted, contents_.delay + contents_.frames))
                return;
            if (all && trouble_.failed())
                contents_.missing = trouble_; // or the next time it would end as if nothing had been wrong
            return finish(trouble_.failed() ? trouble_ : !all ? cutShort() : contents_.missing.failed() ? contents_.missing : codec_->missing());
        }
        if (step_ == Step::Packet) {
            guessed_ = guessed_ || packet_.guessed;
            reason = codec_->decode(packet_, block_);
            if (!reason.failed() && !block_.hollow && packet_.frames && block_.frames != packet_.frames)
                reason = damagedHere();
            if (!reason.failed() && !block_.hollow)
                reason = weigh();
            if (!reason.failed() && wary_ > 0) {
                wary_ -= std::max<int64_t>(block_.frames, 1);
                block_.hollow = true;
            }
            if (reason.failed() && packet_.cut)
                reason = cutShort();
        }
        missed_ = reason.failed();
        if (missed_ || block_.hollow) {
            if (!trouble_.failed())
                trouble_ = missed_ ? reason : damagedHere();
            if (!missed_ && block_.behind > 0)
                rightFrom_ = packet_.frame + packet_.frames + block_.behind;
            spent_ += packet_.data.size() + 64;
            if (reason.fault == Fault::CannotRead || spent_ >= reach || (missed_ && !container_->skip(reach - spent_)))
                return finish(why(trouble_));
            continue;
        }

        const int64_t last = packet_.frame + int64_t(block_.frames), first = std::max(packet_.frame, rightFrom_), after = std::min(last, end);
        reached_ = std::max<int64_t>(last - contents_.delay, 0);
        if (block_.frames == 0 || last <= rightFrom_)
            continue;
        if (after > wanted) {
            const int64_t lost = std::max<int64_t>(first - wanted, 0);
            if (silentToTheEnd(wanted, end))
                return;
            if (lost > mostLost() || after <= first)
                return finish(trouble_.failed() ? trouble_ : damaged("A piece of the sound is missing here."));
            blockAt_ = uint32_t(std::max(wanted, first) - packet_.frame);
            blockEnd_ = uint32_t(after - packet_.frame);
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
        reader_->anew();
        if (after > wanted)
            return;
    }
}

// Hardly a format can prove that its floats are right, and what a packet says of its loudness is often a single number.
// Where a file holds the floats themselves, a few wrong ones cost nothing else: they are silent (sound/widen.h), and told.
Reason Track::weigh()
{
    const Format &format = contents_.format;
    const bool wide = format.type == SampleType::F64;
    if ((format.type != SampleType::F32 && !wide) || contents_.codec == CodecId::Ape) // that one has a checksum of them
        return {};
    const bool stored = contents_.codec == CodecId::Pcm || contents_.codec == CodecId::WavPack;
    const double most = stored ? kMostSound : kLoudest;
    const std::vector<uint32_t> wrong
        = wide ? wrongFrames<double>(block_, format.channels, most) : wrongFrames<float>(block_, format.channels, most);
    if (wrong.size() > (stored ? kMostWrong : 0)) {
        codec_->reset(); // what it remembers of this packet is wrong too
        wary_ = codec_->soft(); // until then it may only be quieter because it began anew
        return damagedHere();
    }
    for (const uint32_t i : wrong) {
        const int64_t frame = packet_.frame + i - contents_.delay;
        if (frame >= 0 && (contents_.frames < 0 || frame < contents_.frames)) // it is part of the song
            remember({ frame, 1, true });
    }
    return {};
}

// Puts the wanted part of the block behind what is ready.
void Track::append()
{
    const size_t frameBytes = contents_.format.frameBytes(), count = blockEnd_ - blockAt_;
    // Of a long packet what lies before the wanted part is kept too, for the next jump.
    const size_t before = contents_.longest && ready_ == 0 ? blockAt_ : 0;
    const uint8_t *from = block_.bytes.data() + (blockAt_ - before) * frameBytes;
    sound_.erase(sound_.begin(), sound_.begin() + ptrdiff_t(at_ * frameBytes));
    sound_.resize(ready_ * frameBytes); // a jump has left something
    sound_.insert(sound_.end(), from, from + (before + count) * frameBytes);
    clean_ -= std::min(clean_, at_);
    at_ = before;
    if (const size_t part = std::min(rising_, count); part > 0) {
        clean_ = at_ + ready_ + part;
        scale(contents_.format, sound_.data() + (at_ + ready_) * frameBytes, part, double(edge_ - rising_ + 1), 1, edge_);
        rising_ -= part;
    }
    ready_ += count;
}

// The sound that is ready ends in silence.
void Track::fadeOut()
{
    const size_t part = std::min(ready_, edge_);
    clean_ = at_ + ready_ + 1; // nobody goes back to before a gap or a sudden end without finding it again
    if (part > 0)
        scale(contents_.format, sound_.data() + (at_ + ready_ - part) * contents_.format.frameBytes(), part, double(part), -1, part);
}

// Where the file cannot be read, that is the reason, whatever was made of the rest.
Reason Track::why(Reason made) const
{
    return reader_->failed() ? reader_->trouble() : std::move(made);
}

// Sound that breaks off before its end fades out.
void Track::finish(Reason reason)
{
    if (reason.failed() && reason.fault != Fault::Unsupported)
        fadeOut();
    closed_ = over_ = true;
    ending_ = std::move(reason);
}

// A frame that says itself that it is damaged takes the beginning of the next ones with it. If the song ends before there is right
// sound again, it is silent as far as that, and not broken off.
bool Track::silentToTheEnd(int64_t wanted, int64_t end)
{
    if (rightFrom_ < end || end - wanted > mostLost())
        return false;
    remember({ wanted - contents_.delay, end - wanted, !guessed_ });
    fadeOut();
    silence_ = end - wanted;
    blockAt_ = blockEnd_ = 0;
    closed_ = true;
    guessed_ = false;
    trouble_ = {};
    return true;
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
