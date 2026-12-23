// Opus through libopus, always at 48 kHz, its own rate.
#include <opus_multistream.h>

#include <algorithm>

#include "../../base/bytes.h"
#include "../codec.h"
#include "../vorbis_order.h"

namespace srpss_audio {

namespace {

constexpr int kMostFrames = 5760; // of one packet: 120 ms
constexpr int kMissing = 960;     // 20 ms, the usual packet

class OpusCodec final : public Codec {
public:
    ~OpusCodec() override
    {
        if (decoder_)
            opus_multistream_decoder_destroy(decoder_);
    }

    // The setup is the stream's first packet, "OpusHead".
    Reason open(Contents &contents) override
    {
        const std::vector<uint8_t> &head = contents.setup;
        const uint32_t channels = head.size() >= 19 ? head[9] : 0, family = channels ? head[18] : 0;
        if (channels == 0 || (head[8] & 0xF0) != 0)
            return damaged("The description of the sound is damaged.");
        int streams = 1, coupled = channels == 2 ? 1 : 0;
        uint8_t map[256] = { 0, 1 };
        if (family == 0) {
            if (channels > 2)
                return damaged("The description of the sound is damaged.");
        } else if (family == 1 || family == 255) {
            if (head.size() < 21 + size_t(channels) || (family == 1 && channels > 8))
                return damaged("The description of the sound is damaged.");
            streams = head[19], coupled = head[20];
            for (uint32_t c = 0; c < channels; ++c)
                map[c] = head[21 + (family == 1 ? vorbisChannel(channels, c) : c)];
        } else {
            return unsupported("This Opus file holds sound for a whole sphere, which is not supported.");
        }
        contents.format = { 48000, channels, family == 255 ? 0 : usualLayout(channels), SampleType::F32, 32, false };
        if (!contents.format.usable())
            return unsupported("The file's number of channels is not supported.");
        channels_ = channels;
        int problem = OPUS_OK;
        decoder_ = opus_multistream_decoder_create(48000, int(channels), streams, coupled, map, &problem);
        // The gain belongs to the format: every player has to apply it.
        if (!decoder_ || opus_multistream_decoder_ctl(decoder_, OPUS_SET_GAIN(int16_t(le16(head.data() + 16)))) != OPUS_OK)
            return damaged("The description of the sound is damaged.");
        contents.delay = le16(head.data() + 10);
        return {};
    }

    void reset() override { opus_multistream_decoder_ctl(decoder_, OPUS_RESET_STATE); }

    Reason decode(const Packet &packet, Block &block) override
    {
        block.hollow = false;
        float *to = block.room<float>(uint32_t(kMostFrames), channels_);
        // The decoder is told that something is missing. It then takes the next packet with care: what that one only says as a
        // difference from the lost one could otherwise come out loud.
        if (packet.fresh && opus_multistream_decode_float(decoder_, nullptr, 0, to, kMissing, 0) < 0)
            return damagedHere();
        const int got = opus_multistream_decode_float(decoder_, packet.data.data(), int(packet.data.size()), to, kMostFrames, 0);
        if (got <= 0)
            return damagedHere();
        block.frames = uint32_t(got);
        return {};
    }

    int64_t span(const uint8_t *packet, size_t n, int64_t &) const override
    {
        const int frames = opus_packet_get_nb_samples(packet, int(n), 48000);
        return frames > 0 && frames <= kMostFrames ? frames : -1;
    }

    // The decoder comes back to the state it would have had, it never reaches it. The format's own rule, 80 ms, still leaves
    // a difference that can be measured; half a second costs a few thousandths of one.
    int64_t runUp() const override { return 24000; }

private:
    OpusMSDecoder *decoder_ = nullptr;
    uint32_t channels_ = 0;
};

} // namespace

std::unique_ptr<Codec> makeOpusCodec() { return std::make_unique<OpusCodec>(); }

} // namespace srpss_audio
