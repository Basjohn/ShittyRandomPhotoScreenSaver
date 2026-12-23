// Monkey's Audio from version 3.93 on, unpacked by our own code. What the format is was read in the source of its own SDK
// (BSD-3-Clause), of which nothing is in here.
//
// A packet is one frame: a checksum of the finished sound, sometimes a word about channels that are silent or equal, and a
// range coder's bytes to the end. Out of these come numbers, channel by channel for every frame of sound; each channel's
// numbers go through its long filters and then through a short predictor, which in a pair also looks at the other channel;
// at last a pair is turned from middle and difference into left and right. All of it starts afresh with every packet, and
// everything learns from every number, so a packet can only be unpacked from its beginning.
//
// A packet of CD sound lasts between 1.7 and 27 seconds. It is unpacked in small slices, so that a jump elsewhere need not
// wait for its end, and it is believed as a whole or not at all: only the last slice tells whether the checksum is right.
#include <algorithm>

#include "../../base/bytes.h"
#include "../codec.h"
#include "ape_filter.h"
#include "ape_numbers.h"
#include "ape_predictor.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kSlice = 2048; // frames

// From the packet's bytes to the numbers as they were in the original, for all channels.
class Unpacker {
public:
    virtual ~Unpacker() = default;
    virtual void start(ApeRules rules) = 0;
    // `frames` more of them, frame after frame. `coded`: how many channels the packet has, 0: silence, 1 of two: both are
    // the same. False: these are no numbers of an encoder.
    virtual bool unpack(RangeDecoder &in, uint32_t coded, uint32_t frames, int32_t *to) = 0;
};

template <typename T>
class UnpackerFor final : public Unpacker {
public:
    UnpackerFor(uint32_t version, uint32_t level, uint32_t channels, uint32_t bits)
        : version_(version), channels_(channels), paired_(bits == 16 || bits == 24), lanes_(channels)
    {
        for (Lane &lane : lanes_) {
            lane.sound.resize(kSlice);
            if (level == 2000)
                lane.filters.emplace_back(16u, 11u);
            if (level == 3000)
                lane.filters.emplace_back(64u, 11u);
            if (level == 5000)
                lane.filters.emplace_back(16u, 11u);
            if (level == 4000)
                lane.filters.emplace_back(32u, 10u);
            if (level >= 4000)
                lane.filters.emplace_back(256u, 13u);
            if (level == 5000)
                lane.filters.emplace_back(1280u, 15u);
        }
    }

    void start(ApeRules rules) override
    {
        rules_ = rules;
        middle_ = 0;
        for (Lane &lane : lanes_) {
            lane.numbers.start();
            lane.predictor.start();
            for (ApeFilter<T> &filter : lane.filters)
                filter.start();
        }
    }

    bool unpack(RangeDecoder &in, uint32_t coded, uint32_t frames, int32_t *to) override
    {
        bool broken = false;
        for (uint32_t i = 0; i < frames && !broken; ++i)
            for (uint32_t c = 0; c < coded; ++c)
                lanes_[c].sound[i] = T(version_ >= 3990 ? lanes_[c].numbers.next(in, broken) : lanes_[c].numbers.nextEarly(in, broken));
        if (broken || in.starved())
            return false;
        for (uint32_t c = 0; c < coded; ++c)
            for (ApeFilter<T> &filter : lanes_[c].filters)
                filter.run(lanes_[c].sound.data(), frames, rules_);

        if (coded == 0)
            std::fill_n(to, size_t(frames) * channels_, 0);
        else if (channels_ == 2)
            finishPair(coded, frames, to);
        else
            finishAlone(frames, to);
        return true;
    }

private:
    struct Lane {
        ApeNumbers numbers;
        std::vector<ApeFilter<T>> filters;
        ApePredictor<T> predictor;
        std::vector<T> sound; // a slice, on its way
    };

    // Of a pair the difference was coded first, before 3.95 the middle. Each one leans on what is known of the other.
    void finishPair(uint32_t coded, uint32_t frames, int32_t *to)
    {
        Lane &first = lanes_[0], &second = lanes_[1];
        for (uint32_t i = 0; i < frames; ++i, to += 2) {
            int32_t difference = 0;
            if (version_ < 3950) {
                middle_ = first.predictor.nextEarly(first.sound[i]);
                difference = coded == 2 ? second.predictor.nextEarly(second.sound[i]) : 0;
            } else if (coded == 1) {
                middle_ = first.predictor.next(first.sound[i], 0, rules_.wide);
            } else {
                difference = first.predictor.next(first.sound[i], middle_, rules_.wide);
                middle_ = second.predictor.next(second.sound[i], difference, rules_.wide);
            }
            part(middle_, difference, to);
        }
    }

    void finishAlone(uint32_t frames, int32_t *to)
    {
        for (uint32_t c = 0; c < channels_; ++c) {
            Lane &lane = lanes_[c];
            for (uint32_t i = 0; i < frames; ++i)
                to[size_t(i) * channels_ + c]
                    = version_ < 3950 ? lane.predictor.nextEarly(lane.sound[i]) : lane.predictor.next(lane.sound[i], 0, rules_.wide);
        }
        // The pairs of front, back and side speakers. The encoder knows no others, none at all in five channels and none in
        // 8 and 32 bit sound.
        if (paired_ && channels_ >= 4 && channels_ != 5)
            for (uint32_t i = 0; i < frames; ++i, to += channels_) {
                part(to[0], to[1], to);
                const uint32_t back = channels_ == 4 ? 2 : 4;
                part(to[back], to[back + 1], to + back);
                if (channels_ >= 8)
                    part(to[6], to[7], to + 6);
            }
    }

    static void part(int32_t middle, int32_t difference, int32_t *to)
    {
        const uint32_t left = uint32_t(middle) - uint32_t(difference / 2);
        to[0] = int32_t(left);
        to[1] = int32_t(left + uint32_t(difference));
    }

    uint32_t version_, channels_;
    bool paired_;
    std::vector<Lane> lanes_; // in the order they are coded in
    ApeRules rules_;
    int32_t middle_ = 0; // of the last frame
};

class ApeCodec final : public Codec {
public:
    // The setup is the version and the level, two bytes each.
    Reason open(Contents &contents) override
    {
        if (contents.setup.size() != 4)
            return damaged("The description of the sound is damaged.");
        const uint32_t version = le16(contents.setup.data()), level = le16(contents.setup.data() + 2);
        channels_ = contents.format.channels, bits_ = contents.format.bits, isFloat_ = contents.format.type == SampleType::F32;
        if (level < 1000 || level > 5000 || level % 1000 || (bits_ != 8 && bits_ != 16 && bits_ != 24 && bits_ != 32) || !channels_)
            return damaged("The description of the sound is damaged.");
        rules_.early = version < 3980;
        if (bits_ == 32)
            unpacker_ = std::make_unique<UnpackerFor<int64_t>>(version, level, channels_, bits_);
        else
            unpacker_ = std::make_unique<UnpackerFor<int32_t>>(version, level, channels_, bits_);
        mixed_.resize(size_t(kSlice) * channels_);
        return {};
    }

    void reset() override { state_ = State::Idle; } // every packet stands on its own

    bool prepare(const Packet &packet, Block &block) override
    {
        if (state_ == State::Idle)
            begin(packet, block);
        else if (state_ == State::Busy)
            step(packet, block);
        return state_ == State::Busy;
    }

    Reason decode(const Packet &packet, Block &block) override
    {
        while (prepare(packet, block)) { }
        const bool good = state_ == State::Good;
        state_ = State::Idle;
        if (good)
            return {};
        block.frames = 0;
        return damagedHere();
    }

private:
    enum class State : uint8_t { Idle, Busy, Good, Bad };

    void begin(const Packet &packet, Block &block)
    {
        state_ = State::Bad;
        block.frames = 0;
        block.hollow = false;
        const uint8_t *bytes = packet.data.data();
        const size_t n = packet.data.size();
        if (n < 9 || packet.frames <= 0)
            return;
        wanted_ = be32(bytes);
        head_ = 5; // one byte behind it means nothing
        coded_ = channels_;
        if (wanted_ & 0x80000000u) {
            const uint32_t codes = be32(bytes + 4);
            head_ += 4;
            if (channels_ == 1 ? (codes & 1) != 0 : channels_ == 2 && (codes & 3) == 3)
                coded_ = 0;
            else if (channels_ == 2 && (codes & 4))
                coded_ = 1;
        }
        wanted_ &= 0x7FFFFFFF;
        // The likeliest number of all still takes 1.74 bits. So a packet cannot promise more sound than it has room for,
        // unless it is silent.
        if (n < head_ || uint64_t(packet.frames) * coded_ * 17 / 80 > n)
            return;
        if (isSmall())
            block.room<int16_t>(uint32_t(packet.frames), channels_);
        else
            block.room<int32_t>(uint32_t(packet.frames), channels_);
        restart(packet, again_);
        tried_ = false;
        state_ = State::Busy;
    }

    void restart(const Packet &packet, bool wide)
    {
        in_.start(packet.data.data() + head_, packet.data.data() + packet.data.size());
        rules_.wide = wide;
        unpacker_->start(rules_);
        at_ = 0;
        sum_ = 0xFFFFFFFFu;
    }

    void step(const Packet &packet, Block &block)
    {
        const auto count = uint32_t(std::min<int64_t>(kSlice, packet.frames - at_));
        if (!unpacker_->unpack(in_, coded_, count, mixed_.data())) {
            state_ = State::Bad;
            return;
        }
        store(block.bytes.data() + size_t(at_) * channels_ * (isSmall() ? 2 : 4), size_t(count) * channels_);
        at_ += count;
        if (at_ < packet.frames)
            return;
        state_ = (~sum_ >> 1) == wanted_ ? State::Good : State::Bad;
        if (state_ == State::Good) {
            again_ = rules_.wide;
        } else if (bits_ == 24 && !tried_) {
            // Nothing in a file says which of the two ways it was made. The one that was right last time is tried first.
            tried_ = true;
            restart(packet, !rules_.wide);
            state_ = State::Busy;
        }
    }

    // Whether 16 bits hold a sample of the finished sound.
    bool isSmall() const { return bits_ <= 16; }

    // A slice in the track's format. The checksum is that of the samples as a WAV file has them.
    void store(uint8_t *to, size_t samples)
    {
        const int32_t *from = mixed_.data();
        auto *small = reinterpret_cast<int16_t *>(to);
        auto *large = reinterpret_cast<int32_t *>(to);
        switch (bits_) {
        case 8:
            raw_.resize(samples);
            for (size_t i = 0; i < samples; ++i) {
                raw_[i] = uint8_t(uint32_t(from[i]) + 128);
                small[i] = int16_t(uint32_t(from[i]) << 8);
            }
            sum_ = crc32LowFirst(sum_, raw_.data(), samples);
            break;
        case 16:
            for (size_t i = 0; i < samples; ++i)
                small[i] = int16_t(from[i]);
            sum_ = crc32LowFirst(sum_, to, samples * 2);
            break;
        case 24:
            raw_.resize(samples * 3);
            for (size_t i = 0; i < samples; ++i) {
                const auto value = uint32_t(from[i]);
                raw_[3 * i] = uint8_t(value), raw_[3 * i + 1] = uint8_t(value >> 8), raw_[3 * i + 2] = uint8_t(value >> 16);
                large[i] = int32_t(value << 8);
            }
            sum_ = crc32LowFirst(sum_, raw_.data(), samples * 3);
            break;
        default:
            std::copy_n(from, samples, large);
            sum_ = crc32LowFirst(sum_, to, samples * 4);
            // Floats were turned into whole numbers of the same order: near ones of near size, and below zero backwards.
            for (size_t i = 0; isFloat_ && i < samples; ++i) {
                const uint32_t value = uint32_t(from[i]) ^ 0x3C000000u;
                large[i] = int32_t(value & 0x80000000u ? ~value | 0x80000000u : value);
            }
        }
    }

    uint32_t channels_ = 0, bits_ = 0;
    bool isFloat_ = false;
    std::unique_ptr<Unpacker> unpacker_;

    // The packet that is being unpacked.
    State state_ = State::Idle;
    RangeDecoder in_;
    ApeRules rules_;
    size_t head_ = 0;
    uint32_t coded_ = 0;
    int64_t at_ = 0; // frames that are done
    uint32_t wanted_ = 0, sum_ = 0;
    bool tried_ = false; // the other way of computing too
    bool again_ = false; // the last good packet was computed the wide way
    std::vector<int32_t> mixed_;
    std::vector<uint8_t> raw_;
};

} // namespace

std::unique_ptr<Codec> makeApeCodec() { return std::make_unique<ApeCodec>(); }

} // namespace srpss_audio