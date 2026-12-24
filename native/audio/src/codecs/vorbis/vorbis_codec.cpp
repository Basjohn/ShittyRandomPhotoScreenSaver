// Vorbis through libvorbis.
#include <vorbis/codec.h>

#include <algorithm>

#include "../../base/bytes.h"
#include "../codec.h"
#include "../vorbis_books.h"
#include "../vorbis_order.h"

namespace srpss_audio {

namespace {

constexpr size_t kInfoBytes = 30; // the first header; the tables follow it in the setup
constexpr uint64_t kMostWords = 1u << 20; // in all code books. Encoders come to some ten thousand

class VorbisCodec final : public Codec {
public:
    VorbisCodec()
    {
        vorbis_info_init(&info_);
        vorbis_comment_init(&comment_);
    }
    ~VorbisCodec() override
    {
        if (open_) {
            vorbis_block_clear(&block_);
            vorbis_dsp_clear(&dsp_);
        }
        vorbis_comment_clear(&comment_);
        vorbis_info_clear(&info_);
    }

    Reason open(Contents &contents) override
    {
        // libvorbis wants the comments too, before the tables. They are none of its business: it gets empty ones.
        uint8_t comments[] = { 3, 'v', 'o', 'r', 'b', 'i', 's', 0, 0, 0, 0, 0, 0, 0, 0, 1 };
        std::vector<uint8_t> &setup = contents.setup;
        if (setup.size() > kInfoBytes && vorbisWords(setup.data() + kInfoBytes, setup.size() - kInfoBytes) > kMostWords)
            return unsupported("The file's tables are far larger than any encoder makes them.");
        if (setup.size() <= kInfoBytes || !header(setup.data(), kInfoBytes, 0) || !header(comments, sizeof comments, 1)
            || !header(setup.data() + kInfoBytes, setup.size() - kInfoBytes, 2))
            return damaged("The description of the sound is damaged.");
        channels_ = uint32_t(info_.channels);
        contents.format = { uint32_t(info_.rate), channels_, usualLayout(channels_), SampleType::F32, 32, false };
        if (info_.rate <= 0 || !contents.format.usable())
            return unsupported("The file's rate or number of channels is not supported.");
        if (vorbis_synthesis_init(&dsp_, &info_) != 0)
            return damaged("The description of the sound is damaged.");
        vorbis_block_init(&dsp_, &block_);
        open_ = true;
        return {};
    }

    void reset() override { vorbis_synthesis_restart(&dsp_); }

    Reason decode(const Packet &packet, Block &block) override
    {
        ogg_packet given = wrap(packet.data.data(), packet.data.size());
        if (packet.fresh)
            reset();
        if (vorbis_synthesis(&block_, &given) != 0 || vorbis_synthesis_blockin(&dsp_, &block_) != 0)
            return damagedHere();
        float **planes = nullptr;
        const int frames = vorbis_synthesis_pcmout(&dsp_, &planes);
        block.hollow = frames <= 0 && packet.frames > 0; // the half it shares with the packet before it is not there
        float *to = block.room<float>(uint32_t(std::max(frames, 0)), channels_);
        for (uint32_t c = 0; c < channels_ && frames > 0; ++c) {
            const float *from = planes[vorbisChannel(channels_, c)];
            for (int i = 0; i < frames; ++i)
                to[size_t(i) * channels_ + c] = from[i];
        }
        vorbis_synthesis_read(&dsp_, frames);
        return {};
    }

    // Two neighbouring packets overlap: each gives a quarter of its own size and a quarter of the one before it. The first
    // one gives nothing.
    int64_t span(const uint8_t *packet, size_t n, int64_t &memory) const override
    {
        ogg_packet given = wrap(packet, n);
        const long size = vorbis_packet_blocksize(const_cast<vorbis_info *>(&info_), &given);
        if (size <= 0)
            return -1;
        const int64_t frames = memory ? (memory + size) / 4 : 0;
        memory = size;
        return frames;
    }
    bool linked() const override { return true; }

private:
    static ogg_packet wrap(const uint8_t *data, size_t n)
    {
        ogg_packet packet = {};
        packet.packet = const_cast<uint8_t *>(data); // it only reads
        packet.bytes = long(n);
        packet.granulepos = -1;
        return packet;
    }

    bool header(const uint8_t *data, size_t n, int number)
    {
        ogg_packet packet = wrap(data, n);
        packet.b_o_s = number == 0;
        packet.packetno = number;
        return vorbis_synthesis_headerin(&info_, &comment_, &packet) == 0;
    }

    vorbis_info info_ = {};
    vorbis_comment comment_ = {};
    vorbis_dsp_state dsp_ = {};
    vorbis_block block_ = {};
    uint32_t channels_ = 0;
    bool open_ = false;
};

} // namespace

std::unique_ptr<Codec> makeVorbisCodec() { return std::make_unique<VorbisCodec>(); }

} // namespace srpss_audio
