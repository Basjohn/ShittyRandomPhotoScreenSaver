// FLAC through libFLAC. It gets the stream's description once and then one whole frame at a time.
#include <FLAC/stream_decoder.h>

#include <algorithm>
#include <cstring>

#include "../../containers/flac_header.h"
#include "../codec.h"

namespace srpss_audio {

namespace {

class FlacCodec final : public Codec {
public:
    ~FlacCodec() override
    {
        if (decoder_)
            FLAC__stream_decoder_delete(decoder_);
    }

    Reason open(Contents &contents) override
    {
        if (contents.setup.size() != kFlacInfoBytes)
            return damaged("The description of the sound is damaged.");
        info_ = readFlacInfo(contents.setup.data());
        format_ = contents.format;
        std::vector<uint8_t> head { 'f', 'L', 'a', 'C', 0x80, 0, 0, uint8_t(kFlacInfoBytes) };
        head.insert(head.end(), contents.setup.begin(), contents.setup.end());
        feed(head.data(), head.size());
        decoder_ = FLAC__stream_decoder_new();
        if (!decoder_
            || FLAC__stream_decoder_init_stream(decoder_, onRead, nullptr, nullptr, nullptr, nullptr, onFrame, nullptr,
                                                onError, this)
                != FLAC__STREAM_DECODER_INIT_STATUS_OK
            || !FLAC__stream_decoder_process_until_end_of_metadata(decoder_) || broken_)
            return damaged("The description of the sound is damaged.");
        return {};
    }

    void reset() override { }

    Reason decode(const Packet &packet, Block &block) override
    {
        // Every frame stands on its own, so libFLAC starts afresh with each: nothing of the last one is left in it.
        block.frames = 0;
        block.hollow = false;
        block_ = &block;
        feed(packet.data.data(), packet.data.size());
        if (!FLAC__stream_decoder_flush(decoder_) || !FLAC__stream_decoder_process_single(decoder_) || broken_
            || block.frames == 0)
            return starved_ && !broken_ ? cutShort() : damagedHere();
        return {};
    }

    int64_t span(const uint8_t *packet, size_t n, int64_t &) const override
    {
        FlacFrame frame;
        const bool isOurs = readFlacFrame(packet, n, info_, frame) && frame.rate == format_.rate && frame.channels == format_.channels;
        return isOurs ? int64_t(frame.samples) : -1;
    }

private:
    void feed(const uint8_t *bytes, size_t n) { bytes_ = bytes, left_ = n, broken_ = starved_ = false; }

    static FLAC__StreamDecoderReadStatus onRead(const FLAC__StreamDecoder *, FLAC__byte buffer[], size_t *bytes, void *self)
    {
        auto *codec = static_cast<FlacCodec *>(self);
        *bytes = std::min(*bytes, codec->left_);
        if (*bytes == 0) {
            codec->starved_ = true;
            return FLAC__STREAM_DECODER_READ_STATUS_END_OF_STREAM;
        }
        std::memcpy(buffer, codec->bytes_, *bytes);
        codec->bytes_ += *bytes, codec->left_ -= *bytes;
        return FLAC__STREAM_DECODER_READ_STATUS_CONTINUE;
    }

    static FLAC__StreamDecoderWriteStatus onFrame(const FLAC__StreamDecoder *, const FLAC__Frame *frame,
                                                  const FLAC__int32 *const channels[], void *self)
    {
        auto *codec = static_cast<FlacCodec *>(self);
        // A frame may be narrower than the others: its numbers keep their size.
        const uint32_t count = frame->header.blocksize, width = codec->format_.channels, bits = frame->header.bits_per_sample;
        if (!codec->block_ || codec->block_->frames || frame->header.channels != width || bits > codec->format_.bits) {
            codec->broken_ = true;
            return FLAC__STREAM_DECODER_WRITE_STATUS_ABORT;
        }
        if (codec->format_.type == SampleType::S16) {
            int16_t *to = codec->block_->room<int16_t>(count, width);
            for (uint32_t i = 0; i < count; ++i)
                for (uint32_t c = 0; c < width; ++c)
                    *to++ = int16_t(uint32_t(channels[c][i]) << (16 - bits));
        } else {
            int32_t *to = codec->block_->room<int32_t>(count, width);
            for (uint32_t i = 0; i < count; ++i)
                for (uint32_t c = 0; c < width; ++c)
                    *to++ = int32_t(uint32_t(channels[c][i]) << (32 - bits));
        }
        return FLAC__STREAM_DECODER_WRITE_STATUS_CONTINUE;
    }

    static void onError(const FLAC__StreamDecoder *, FLAC__StreamDecoderErrorStatus, void *self)
    {
        static_cast<FlacCodec *>(self)->broken_ = true;
    }

    FLAC__StreamDecoder *decoder_ = nullptr;
    FlacInfo info_;
    Format format_;
    const uint8_t *bytes_ = nullptr;
    size_t left_ = 0;
    Block *block_ = nullptr;
    bool broken_ = false;
    bool starved_ = false; // libFLAC wanted more than the frame has: it is cut off
};

} // namespace

std::unique_ptr<Codec> makeFlacCodec() { return std::make_unique<FlacCodec>(); }

} // namespace srpss_audio
