#include "track.h"

#include <algorithm>
#include <cstring>
#include <limits>

namespace srpss_audio {

std::unique_ptr<Codec> makePcmCodec();
std::unique_ptr<Codec> makeFlacCodec();
std::unique_ptr<Codec> makeMp3Codec();
std::unique_ptr<Codec> makeOpusCodec();
std::unique_ptr<Codec> makeVorbisCodec();
std::unique_ptr<Codec> makeAlacCodec();
std::unique_ptr<Codec> makeWavPackCodec();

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
    }
    return nullptr;
}

std::unique_ptr<Track> Track::open(std::unique_ptr<Reader> reader, Reason &reason)
{
    auto track = std::unique_ptr<Track>(new Track(std::move(reader)));
    track->container_ = openContainer(*track->reader_, track->contents_, reason);
    if (!track->container_)
        return nullptr;
    track->codec_ = makeCodec(track->contents_.codec);
    reason = track->codec_ ? track->codec_->open(track->contents_) : unsupported("This kind of sound is not supported yet.");
    if (!reason.failed())
        reason = track->container_->measure(*track->codec_, track->contents_);
    if (!reason.failed() && !track->contents_.format.usable())
        reason = unsupported("The file's rate or number of channels is not supported.");
    return reason.failed() ? nullptr : std::move(track);
}

size_t Track::read(void *to, size_t wanted)
{
    auto *out = static_cast<uint8_t *>(to);
    const size_t frameBytes = contents_.format.frameBytes();
    size_t done = 0;
    while (done < wanted && (blockAt_ < blockEnd_ || advance())) {
        const size_t part = std::min<size_t>(wanted - done, blockEnd_ - blockAt_);
        std::memcpy(out + done * frameBytes, block_.bytes.data() + blockAt_ * frameBytes, part * frameBytes);
        blockAt_ += uint32_t(part);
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
    blockAt_ = blockEnd_ = 0;
    ended_ = false;
    ending_ = {};
    codec_->reset();
    if (Reason reason = container_->seek(contents_.delay + position_); reason.failed())
        end(std::move(reason));
}

bool Track::readAhead()
{
    return reader_->readAhead();
}

bool Track::end(Reason reason)
{
    ended_ = true;
    ending_ = std::move(reason);
    return false;
}

// Unpacks packets until one holds the frame wanted next. False: the track has ended.
bool Track::advance()
{
    const int64_t wanted = contents_.delay + position_;
    while (!ended_) {
        if (contents_.frames >= 0 && position_ >= contents_.frames)
            return end(contents_.missing);
        Reason reason;
        const Step step = container_->next(packet_, reason);
        if (step == Step::Failed)
            return end(std::move(reason));
        if (step == Step::End) {
            if (contents_.frames < 0 && reached_ >= 0) {
                contents_.frames = reached_;
                position_ = std::min(position_, reached_);
            }
            return end(position_ < contents_.frames ? cutShort() : contents_.missing);
        }
        reason = codec_->decode(packet_, block_);
        if (!reason.failed() && packet_.frames && block_.frames != packet_.frames)
            reason = damaged("The file is damaged here.");
        if (reason.failed())
            return end(std::move(reason));

        const int64_t first = packet_.frame;
        int64_t after = first + block_.frames;
        reached_ = std::max<int64_t>(after - contents_.delay, 0);
        if (contents_.frames >= 0)
            after = std::min(after, contents_.delay + contents_.frames);
        if (after <= wanted)
            continue;
        if (first > wanted)
            return end(damaged("A piece of the sound is missing here."));
        if (packet_.gap || (block_.hollow && !packet_.runUp))
            ++gaps_;
        blockAt_ = uint32_t(wanted - first);
        blockEnd_ = uint32_t(after - first);
        return true;
    }
    return false;
}

} // namespace srpss_audio
