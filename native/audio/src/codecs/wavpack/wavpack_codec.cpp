// WavPack through its own library. That one insists on reading files, so it gets one that never ends: whatever packet is
// wanted next lies in front of it. In its streaming mode it takes every block as it comes, wherever it belongs.
#include <wavpack/wavpack.h>

#include <algorithm>

#include "../../base/bytes.h"
#include "../codec.h"

namespace srpss_audio {

namespace {

class WavPackCodec final : public Codec {
public:
    ~WavPackCodec() override
    {
        if (file_)
            WavpackCloseFile(file_);
    }

    // The setup is the first packet. The library learns the format from it and unpacks it once, so that it stands before a
    // new block from then on.
    Reason open(Contents &contents) override
    {
        const std::vector<uint8_t> &first = contents.setup;
        if (!begin(first))
            return damaged("The beginning of the file is damaged.");
        channels_ = uint32_t(WavpackGetNumChannels(file_));
        width_ = uint32_t(WavpackGetBytesPerSample(file_)) * 8;
        const auto layout = uint32_t(WavpackGetChannelMask(file_));
        const bool isFloat = (WavpackGetMode(file_) & MODE_FLOAT) != 0;
        type_ = isFloat ? SampleType::F32 : width_ > 16 ? SampleType::S32 : SampleType::S16;
        contents.format = { WavpackGetSampleRate(file_), channels_, layout, type_,
                            isFloat ? 32 : uint32_t(WavpackGetBitsPerSample(file_)), false };
        if (!contents.format.usable() || width_ < 8 || width_ > 32)
            return unsupported("The file's rate, sample size or number of channels is not supported.");
        const uint32_t frames = le32(first.data() + 20);
        samples_.resize(size_t(frames) * channels_);
        if (WavpackUnpackSamples(file_, samples_.data(), frames) != frames || WavpackGetNumErrors(file_) != 0)
            return damaged("The beginning of the file is damaged.");
        return {};
    }

    void reset() override { } // every packet stands on its own

    Reason decode(const Packet &packet, Block &block) override
    {
        block.frames = 0;
        block.hollow = false;
        const auto frames = uint32_t(packet.frames);
        // After a damaged packet nobody knows where the library stands, so it begins anew with this one.
        if (!intact(packet.data) || (stale_ && !begin(packet.data))) {
            stale_ = true;
            return damagedHere();
        }
        const int errors = stale_ ? 0 : WavpackGetNumErrors(file_);
        if (!stale_)
            feed(packet.data);
        samples_.resize(size_t(frames) * channels_);
        stale_ = WavpackUnpackSamples(file_, samples_.data(), frames) != frames || WavpackGetNumErrors(file_) != errors;
        if (stale_)
            return damagedHere();
        if (type_ == SampleType::S16) {
            int16_t *to = block.room<int16_t>(frames, channels_);
            for (const int32_t sample : samples_)
                *to++ = int16_t(uint32_t(sample) << (16 - width_));
        } else if (type_ == SampleType::S32) {
            int32_t *to = block.room<int32_t>(frames, channels_);
            for (const int32_t sample : samples_)
                *to++ = int32_t(uint32_t(sample) << (32 - width_));
        } else {
            std::copy(samples_.begin(), samples_.end(), block.room<int32_t>(frames, channels_)); // the bits of floats
        }
        return {};
    }

private:
    // The library may take a broken block for silence and say nothing. Here it is damage. The container has checked that
    // the packet is made of whole blocks.
    static bool intact(const std::vector<uint8_t> &packet)
    {
        for (size_t at = 0; at < packet.size(); at += size_t(le32(packet.data() + at + 4)) + 8)
            if (!WavpackVerifySingleBlock(const_cast<uint8_t *>(packet.data() + at), 1)) // it only reads
                return false;
        return packet.size() >= 32;
    }

    // Opens the library on this packet. False: it is damaged, or not of this sound.
    bool begin(const std::vector<uint8_t> &packet)
    {
        static WavpackStreamReader64 reader = { onRead, nullptr, onPlace, onSeek, onStep, onPutBack, onLength, onCanSeek, nullptr, nullptr };
        char problem[81] = {};
        if (file_)
            WavpackCloseFile(file_);
        file_ = nullptr;
        feed(packet);
        if (intact(packet))
            file_ = WavpackOpenFileInputEx64(&reader, this, nullptr, problem, OPEN_STREAMING | OPEN_NORMALIZE, 0);
        return file_ && (!channels_ || uint32_t(WavpackGetNumChannels(file_)) == channels_);
    }

    void feed(const std::vector<uint8_t> &packet) { next_ = packet.data(), left_ = packet.size(), putBack_ = -1; }

    static WavPackCodec &self(void *id) { return *static_cast<WavPackCodec *>(id); }
    static int32_t onRead(void *id, void *to, int32_t wanted)
    {
        WavPackCodec &codec = self(id);
        auto *out = static_cast<uint8_t *>(to);
        int32_t done = 0;
        if (codec.putBack_ >= 0 && wanted > 0) {
            out[done++] = uint8_t(codec.putBack_);
            codec.putBack_ = -1;
        }
        const size_t n = std::min(codec.left_, size_t(std::max(wanted - done, 0)));
        std::copy_n(codec.next_, n, out + done);
        codec.next_ += n, codec.left_ -= n, codec.place_ += int64_t(n);
        return done + int32_t(n);
    }
    static int onPutBack(void *id, int byte) { return self(id).putBack_ = byte; }
    static int64_t onPlace(void *id) { return self(id).place_; }
    static int onSeek(void *, int64_t) { return -1; }
    static int onStep(void *, int64_t, int) { return -1; }
    static int64_t onLength(void *) { return 0; }
    static int onCanSeek(void *) { return 0; }

    WavpackContext *file_ = nullptr;
    const uint8_t *next_ = nullptr;
    size_t left_ = 0;
    int putBack_ = -1;
    int64_t place_ = 0;
    uint32_t channels_ = 0, width_ = 0; // of the numbers it gives, in bits
    SampleType type_ = SampleType::S16;
    bool stale_ = false; // the last packet was damaged
    std::vector<int32_t> samples_;
};

} // namespace

std::unique_ptr<Codec> makeWavPackCodec() { return std::make_unique<WavPackCodec>(); }

} // namespace srpss_audio
