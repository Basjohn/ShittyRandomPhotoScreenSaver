// Apple Lossless, unpacked by our own code. Apple's reference decoder believes every length in its input; this one checks
// them all, and a packet that does not come out exactly at its end is damaged. The format has no checksum: damage that
// leaves every length intact cannot be noticed by anybody.
//
// A packet is a row of elements, each one channel or a pair. An element is either plain numbers or, in this order: how the
// pair was mixed, a linear predictor for each channel, the lowest bytes of every sample as they are, and the predictor's
// errors in an adaptive Golomb code. The predictor adapts its weights with every sample.
#include <algorithm>
#include <bit>

#include "../../base/bytes.h"
#include "../codec.h"

namespace srpss_audio {

namespace {

constexpr size_t kConfigBytes = 24;
constexpr uint32_t kMostFrames = 1u << 20; // of one packet; everybody uses 4096

// Reads a packet bit by bit, highest first. Behind its end there are zeros: they never read as a packet's end mark, which
// is three ones, so a packet that is cut off is always found out.
class Bits {
public:
    Bits(const uint8_t *bytes, size_t n) : bytes_(bytes), size_(n) { }

    uint32_t peek(uint32_t n) const // 1 to 32
    {
        const uint64_t first = at_ >> 3;
        uint64_t word = 0;
        if (first + 8 <= size_)
            word = be64(bytes_ + first);
        else
            for (uint64_t i = first; i < first + 8; ++i)
                word = (word << 8) | (i < size_ ? bytes_[i] : 0u);
        return uint32_t((word << (at_ & 7)) >> (64 - n));
    }
    uint32_t read(uint32_t n)
    {
        const uint32_t value = peek(n);
        at_ += n;
        return value;
    }
    void skip(uint64_t n) { at_ += n; }
    void align() { at_ = (at_ + 7) & ~uint64_t(7); }
    // Nothing is left but zeros.
    bool done()
    {
        for (; at_ < size_ * 8; ++at_)
            if (peek(1))
                return false;
        return true;
    }

private:
    const uint8_t *bytes_;
    uint64_t size_, at_ = 0;
};

// The lowest n bits as a number with a sign.
int32_t wrapped(uint32_t value, uint32_t n) { return int32_t(value << (32 - n)) >> (32 - n); }

class AlacCodec final : public Codec {
public:
    // The setup is the format's own description, 24 bytes.
    Reason open(Contents &contents) override
    {
        const uint8_t *p = contents.setup.data();
        if (contents.setup.size() < kConfigBytes || p[4] != 0)
            return damaged("The description of the sound is damaged.");
        most_ = be32(p), bits_ = p[5], history_ = p[6], start_ = p[7], limit_ = p[8], channels_ = p[9];
        if (most_ == 0 || most_ > kMostFrames || channels_ == 0 || limit_ == 0 || limit_ > 16)
            return damaged("The description of the sound is damaged.");
        if (channels_ > 8 || (bits_ != 16 && bits_ != 20 && bits_ != 24 && bits_ != 32))
            return unsupported("The file's sample size or number of channels is not supported.");
        const uint32_t layout = channels_ == 4 ? 0x107 : channels_ == 8 ? 0xFF : usualLayout(channels_);
        contents.format = { be32(p + 20), channels_, layout, bits_ > 16 ? SampleType::S32 : SampleType::S16, bits_, false };
        return {};
    }

    void reset() override { } // every packet stands on its own

    Reason decode(const Packet &packet, Block &block) override
    {
        block.frames = 0;
        block.hollow = false;
        if (!elements(packet.data.data(), packet.data.size(), block))
            return damaged("The file is damaged here.");
        return {};
    }

    // The first element of sound says how many frames the packet has, if they are not as many as usual.
    int64_t span(const uint8_t *packet, size_t n, int64_t &) const override
    {
        Bits in(packet, n);
        if (nextElement(in) == End)
            return -1;
        in.skip(4 + 12);
        const uint32_t frames = in.read(4) & 8 ? in.read(32) : most_;
        return frames == 0 || frames > most_ ? -1 : int64_t(frames);
    }

private:
    enum Element : uint32_t { Mono = 0, Pair = 1, Data = 4, Subwoofer = 3, Fill = 6, End = 7 };

    // False: the packet is damaged.
    bool elements(const uint8_t *bytes, size_t n, Block &block)
    {
        Bits in(bytes, n);
        uint32_t channel = 0;
        for (;;) {
            const uint32_t kind = nextElement(in);
            if (kind != Mono && kind != Subwoofer && kind != Pair)
                return kind == End && channel == channels_ && in.done();
            const uint32_t width = kind == Pair ? 2 : 1;
            if (channel + width > channels_ || !element(in, block, channel, width))
                return false;
            channel += width;
        }
    }

    // The kind of the next element. Those that hold no sound are stepped over. Zeros read as one more channel.
    static uint32_t nextElement(Bits &in)
    {
        for (;;) {
            const uint32_t kind = in.read(3);
            if (kind == Data) {
                in.skip(4);
                const bool aligned = in.read(1) != 0;
                uint32_t count = in.read(8);
                count += count == 255 ? in.read(8) : 0;
                if (aligned)
                    in.align();
                in.skip(count * 8);
            } else if (kind == Fill) {
                uint32_t count = in.read(4);
                count += count == 15 ? in.read(8) - 1 : 0;
                in.skip(count * 8);
            } else {
                return kind;
            }
        }
    }

    struct Predictor {
        uint32_t mode = 0, shift = 0, history = 0, count = 0;
        int16_t weights[32] = {};
    };

    bool element(Bits &in, Block &block, uint32_t channel, uint32_t width)
    {
        in.skip(4); // the element's number
        if (in.read(12) != 0)
            return false;
        const uint32_t flags = in.read(4), lowBits = ((flags >> 1) & 3) * 8;
        const uint32_t frames = flags & 8 ? in.read(32) : most_;
        if (lowBits == 24 || lowBits >= bits_ || frames == 0 || frames > most_ || (channel && frames != block.frames))
            return false;
        if (!channel) {
            if (bits_ > 16)
                block.room<int32_t>(frames, channels_);
            else
                block.room<int16_t>(frames, channels_);
        }

        if (flags & 1) { // plain numbers
            for (uint32_t i = 0; i < frames; ++i)
                for (uint32_t c = 0; c < width; ++c)
                    put(block, i, channel + c, in.read(bits_));
            return true;
        }

        const uint32_t bits = bits_ - lowBits + (width - 1); // mixing a pair takes one more
        const uint32_t mixShift = in.read(8);
        const int32_t mix = int8_t(in.read(8));
        if (bits > 32 || mixShift > 31)
            return false;
        Predictor predictors[2];
        for (uint32_t c = 0; c < width; ++c) {
            Predictor &p = predictors[c];
            p.mode = in.read(4), p.shift = in.read(4), p.history = history_ * in.read(3) / 4, p.count = in.read(5);
            for (uint32_t i = 0; i < p.count; ++i)
                p.weights[i] = int16_t(in.read(16));
        }
        Bits low = in;
        in.skip(uint64_t(lowBits) * width * frames);
        for (uint32_t c = 0; c < width; ++c) {
            Predictor &p = predictors[c];
            sound_[c].resize(frames);
            if (!errors(in, sound_[c].data(), frames, p.history, bits))
                return false;
            if (p.mode)
                sumUp(sound_[c].data(), frames, bits);
            predict(sound_[c].data(), frames, p, bits);
        }

        const uint32_t kept = bits_ - lowBits;
        for (uint32_t i = 0; i < frames; ++i) {
            int64_t sample[2] = { sound_[0][i], width == 2 ? sound_[1][i] : 0 };
            if (mix) {
                const int64_t apart = sample[1];
                sample[0] += apart - ((mix * apart) >> mixShift);
                sample[1] = sample[0] - apart;
            }
            for (uint32_t c = 0; c < width; ++c) {
                if (sample[c] != wrapped(uint32_t(sample[c]), kept))
                    return false; // louder than the sound can be
                put(block, i, channel + c, (uint32_t(sample[c]) << lowBits) | (lowBits ? low.read(lowBits) : 0));
            }
        }
        return true;
    }

    // The predictor's errors. `mean` follows their size and chooses the code for the next one; a run of zeros has a code of
    // its own.
    bool errors(Bits &in, int32_t *to, uint32_t frames, uint32_t history, uint32_t bits) const
    {
        uint32_t mean = start_, behindRun = 0;
        for (uint32_t i = 0; i < frames;) {
            const uint32_t k = std::min(31u - uint32_t(std::countl_zero((mean >> 9) + 3)), limit_);
            const uint32_t coded = number(in, k, (1u << k) - 1, bits), value = coded + behindRun;
            const uint32_t size = (value + 1) >> 1;
            to[i++] = int32_t(value & 1 ? 0u - size : size);
            mean = coded > 0xFFFF ? 0xFFFF : history * value + mean - ((history * mean) >> 9);
            behindRun = 0;
            if (mean < 128 && i < frames) {
                const uint32_t n = uint32_t(std::countl_zero(mean)) - 24 + ((mean + 16) >> 6);
                const uint32_t zeros = number(in, n, ((1u << n) - 1) & ((1u << limit_) - 1), 16);
                if (zeros > frames - i)
                    return false;
                std::fill_n(to + i, zeros, 0);
                i += zeros;
                behindRun = zeros < 65535 ? 1 : 0;
                mean = 0;
            }
        }
        return true;
    }

    // One number: ones up to a zero, times m, plus k more bits, of which the last is left out where it says nothing. Nine
    // ones: the number itself follows.
    static uint32_t number(Bits &in, uint32_t k, uint32_t m, uint32_t plainBits)
    {
        const auto ones = uint32_t(std::countl_one(in.peek(32)));
        if (ones >= 9) {
            in.skip(9);
            return in.read(plainBits);
        }
        in.skip(ones + 1);
        if (k == 1)
            return ones * m;
        const uint32_t more = in.peek(k);
        in.skip(more < 2 ? k - 1 : k);
        return ones * m + (more < 2 ? 0 : more - 1);
    }

    static void sumUp(int32_t *sound, uint32_t frames, uint32_t bits)
    {
        for (uint32_t i = 1; i < frames; ++i)
            sound[i] = wrapped(uint32_t(sound[i]) + uint32_t(sound[i - 1]), bits);
    }

    // Turns the errors into sound, in place. All arithmetic wraps at 32 bits, as the reference's does.
    static void predict(int32_t *sound, uint32_t frames, Predictor &p, uint32_t bits)
    {
        if (p.count == 0)
            return;
        sumUp(sound, p.count == 31 ? frames : std::min(frames, p.count + 1), bits);
        if (p.count == 31)
            return;
        const uint32_t half = p.shift ? 1u << (p.shift - 1) : 0;
        for (uint32_t i = p.count + 1; i < frames; ++i) {
            const auto base = uint32_t(sound[i - p.count - 1]);
            const int32_t *last = sound + i - 1;
            uint32_t sum = half;
            for (uint32_t k = 0; k < p.count; ++k)
                sum += uint32_t(p.weights[k]) * (uint32_t(last[-ptrdiff_t(k)]) - base);
            int32_t error = sound[i];
            sound[i] = wrapped(uint32_t(error) + base + uint32_t(int32_t(sum) >> p.shift), bits);

            // The weights move towards what would have been right, the oldest first, until the error is used up.
            const int32_t side = (error > 0) - (error < 0);
            for (uint32_t k = p.count; k-- > 0 && side;) {
                const auto away = int32_t(base - uint32_t(last[-ptrdiff_t(k)]));
                const int32_t sign = ((away > 0) - (away < 0)) * side;
                p.weights[k] = int16_t(p.weights[k] - sign);
                const auto step = int32_t(uint32_t(sign) * uint32_t(away)) >> p.shift;
                error = int32_t(uint32_t(error) - (p.count - k) * uint32_t(step));
                if (side > 0 ? error <= 0 : error >= 0)
                    break;
            }
        }
    }

    // One sample in its place; Apple's order of channels becomes ours.
    void put(Block &block, uint32_t frame, uint32_t channel, uint32_t value) const
    {
        static constexpr uint8_t kPlace[9][8] = {
            {}, { 0 }, { 0, 1 }, { 2, 0, 1 }, { 2, 0, 1, 3 }, { 2, 0, 1, 3, 4 }, { 2, 0, 1, 4, 5, 3 }, { 2, 0, 1, 5, 6, 4, 3 },
            { 2, 6, 7, 0, 1, 4, 5, 3 }
        };
        const size_t at = size_t(frame) * channels_ + kPlace[channels_][channel];
        if (bits_ > 16)
            reinterpret_cast<int32_t *>(block.bytes.data())[at] = int32_t(value << (32 - bits_));
        else
            reinterpret_cast<int16_t *>(block.bytes.data())[at] = int16_t(value);
    }

    uint32_t most_ = 0, bits_ = 0, channels_ = 0;
    uint32_t history_ = 0, start_ = 0, limit_ = 0; // of the Golomb code
    std::vector<int32_t> sound_[2];
};

} // namespace

std::unique_ptr<Codec> makeAlacCodec() { return std::make_unique<AlacCodec>(); }

} // namespace srpss_audio
