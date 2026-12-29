// MP3 through minimp3. It gets exactly one frame at a time, so none of its own searching ever runs.
#define MINIMP3_IMPLEMENTATION
#define MINIMP3_FLOAT_OUTPUT
#define MINIMP3_ONLY_MP3
#include <minimp3.h>

#include <algorithm>
#include <cstring>

#include "../codec.h"

namespace srpss_audio {

namespace {

// So far a frame reaches into the sound behind it: half of its last window, and what the filter after that remembers.
constexpr uint32_t kOverlap = 576 + 480;

class Mp3Codec final : public Codec {
public:
    Reason open(Contents &contents) override
    {
        if (contents.setup.size() != 6 || contents.format.channels < 1 || contents.format.channels > 2)
            return damaged("The description of the sound is damaged.");
        std::copy_n(contents.setup.begin(), 4, head_);
        freeBytes_ = (contents.setup[4] << 8) | contents.setup[5];
        channels_ = contents.format.channels;
        reset();
        return {};
    }

    void reset() override
    {
        std::memset(&decoder_, 0, sizeof decoder_);
        // It compares every frame with the last header, and a free format frame gets its length from here.
        std::copy_n(head_, 4, decoder_.header);
        decoder_.free_format_bytes = freeBytes_;
    }

    Reason decode(const Packet &packet, Block &block) override
    {
        if (packet.fresh || decoder_.header[0] == 0) // it has given up on the frame before
            reset();
        block.behind = 0;
        if (packet.spoiled) {
            keep(packet);
            block.room<float>(0, channels_);
            block.hollow = true;
            block.behind = kOverlap;
            return {};
        }
        mp3dec_frame_info_t info = {};
        const int got = mp3dec_decode_frame(&decoder_, packet.data.data(), int(packet.data.size()), sound_, &info);
        const auto frames = uint32_t(packet.frames);
        block.hollow = got != int(frames);
        float *to = block.room<float>(block.hollow ? 0 : frames, channels_);
        if (block.hollow)
            return {};
        if (uint32_t(info.channels) == channels_) {
            std::copy_n(sound_, size_t(frames) * channels_, to);
        } else if (channels_ == 2) { // files may change between one and two channels as they go
            for (uint32_t i = 0; i < frames; ++i)
                to[2 * i] = to[2 * i + 1] = sound_[i];
        } else {
            for (uint32_t i = 0; i < frames; ++i)
                to[i] = 0.5f * (sound_[2 * i] + sound_[2 * i + 1]);
        }
        return {};
    }

private:
    // The packed sound of a frame that is not unpacked goes to what minimp3 keeps for the next ones. They count from its end, so
    // it does no harm that some of it was this frame's own: how much, only the damaged part would say.
    void keep(const Packet &packet)
    {
        uint8_t *const kept = decoder_.reserv_buf;
        const size_t most = sizeof decoder_.reserv_buf, had = size_t(decoder_.reserv), size = packet.data.size();
        const size_t more = std::min(size - std::min<size_t>(packet.spoiled, size), most), stays = std::min(had, most - more);
        std::memmove(kept, kept + (had - stays), stays);
        std::copy_n(packet.data.end() - ptrdiff_t(more), more, kept + stays);
        decoder_.reserv = int(stays + more);
    }

    mp3dec_t decoder_ = {};
    uint8_t head_[4] = {};
    int freeBytes_ = 0;
    uint32_t channels_ = 0;
    float sound_[MINIMP3_MAX_SAMPLES_PER_FRAME] = {};
};

} // namespace

std::unique_ptr<Codec> makeMp3Codec() { return std::make_unique<Mp3Codec>(); }

} // namespace srpss_audio
