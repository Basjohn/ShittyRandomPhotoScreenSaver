// Unpacked samples (WAV, AIFF): only their storage changes, never their value.
#include "pcm.h"

#include <bit>

#include "../../base/bytes.h"
#include "../codec.h"

namespace srpss_audio {

namespace {

// G.711, the telephone laws: 8 bits that stand for 13 and 14.
int16_t fromALaw(uint8_t code)
{
    code ^= 0x55;
    const int step = (code >> 4) & 7;
    int value = ((code & 0x0F) << 4) + 8;
    if (step > 0)
        value = (value + 0x100) << (step - 1);
    return int16_t((code & 0x80) ? value : -value);
}

int16_t fromMuLaw(uint8_t code)
{
    code = uint8_t(~code);
    const int value = ((((code & 0x0F) << 3) + 0x84) << ((code >> 4) & 7)) - 0x84;
    return int16_t((code & 0x80) ? -value : value);
}

template <typename To, typename Each>
void convert(const uint8_t *from, uint32_t step, To *to, size_t count, Each each)
{
    for (size_t i = 0; i < count; ++i, from += step)
        to[i] = each(from);
}

class PcmCodec final : public Codec {
public:
    Reason open(Contents &contents) override
    {
        const std::vector<uint8_t> &setup = contents.setup;
        if (setup.size() == 3)
            layout_ = { PcmKind(setup[0]), setup[1], setup[2] != 0 };
        channels_ = contents.format.channels;
        if (setup.size() != 3 || !layout_.usable() || contents.format.type != layout_.type())
            return unsupported("This kind of unpacked sound is not supported.");
        return {};
    }

    void reset() override { }

    Reason decode(const Packet &packet, Block &block) override
    {
        const uint32_t bytes = layout_.bytes;
        const auto frames = uint32_t(packet.data.size() / (size_t(bytes) * channels_));
        const size_t count = size_t(frames) * channels_;
        const uint8_t *from = packet.data.data();
        const bool big = layout_.bigEndian;
        block.hollow = false;
        switch (layout_.type()) {
        case SampleType::S16: {
            int16_t *to = block.room<int16_t>(frames, channels_);
            if (layout_.kind == PcmKind::ALaw)
                convert(from, 1, to, count, [](const uint8_t *p) { return fromALaw(*p); });
            else if (layout_.kind == PcmKind::MuLaw)
                convert(from, 1, to, count, [](const uint8_t *p) { return fromMuLaw(*p); });
            else if (layout_.kind == PcmKind::Unsigned)
                convert(from, 1, to, count, [](const uint8_t *p) { return int16_t((int(*p) - 128) * 256); });
            else if (bytes == 1)
                convert(from, 1, to, count, [](const uint8_t *p) { return int16_t(int(int8_t(*p)) * 256); });
            else if (big)
                convert(from, 2, to, count, [](const uint8_t *p) { return int16_t(be16(p)); });
            else
                convert(from, 2, to, count, [](const uint8_t *p) { return int16_t(le16(p)); });
            break;
        }
        case SampleType::S32: {
            int32_t *to = block.room<int32_t>(frames, channels_);
            if (bytes == 3 && big)
                convert(from, 3, to, count, [](const uint8_t *p) { return int32_t(be24(p) << 8); });
            else if (bytes == 3)
                convert(from, 3, to, count, [](const uint8_t *p) {
                    return int32_t((uint32_t(p[0]) << 8) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 24));
                });
            else if (big)
                convert(from, 4, to, count, [](const uint8_t *p) { return int32_t(be32(p)); });
            else
                convert(from, 4, to, count, [](const uint8_t *p) { return int32_t(le32(p)); });
            break;
        }
        case SampleType::F32: {
            float *to = block.room<float>(frames, channels_);
            convert(from, 4, to, count, [big](const uint8_t *p) { return std::bit_cast<float>(big ? be32(p) : le32(p)); });
            break;
        }
        case SampleType::F64: {
            double *to = block.room<double>(frames, channels_);
            convert(from, 8, to, count, [big](const uint8_t *p) { return std::bit_cast<double>(big ? be64(p) : le64(p)); });
            break;
        }
        }
        return {};
    }

private:
    PcmLayout layout_;
    uint32_t channels_ = 0;
};

} // namespace

std::unique_ptr<Codec> makePcmCodec() { return std::make_unique<PcmCodec>(); }

} // namespace srpss_audio
