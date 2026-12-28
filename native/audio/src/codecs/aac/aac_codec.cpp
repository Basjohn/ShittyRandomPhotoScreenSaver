// AAC, the profile called LC, and HE-AAC, unpacked by our own code after ISO/IEC 14496-3. In this order:
// aac_channel.cpp brings a channel from bits to its spectrum, this file joins pairs and knows which channel belongs to which
// speaker, filterbank.cpp makes sound of it. In HE-AAC that is the lower half of the sound, at half the rate, and sbr_upper.cpp
// makes the whole of it. The upper half stands behind each channel or pair, where older players find nothing they know. In its second
// version HE-AAC tells there, too, how one channel becomes two sides (sbr_places.cpp).
//
// The format has no checksum. Damage is noticed where the bits make no sense any more, where a packet's sound does not end
// where the packet does, and where it would be far louder than any music is.
#include <algorithm>
#include <bit>
#include <cmath>
#include <optional>

#include "../codec.h"
#include "aac_channel.h"
#include "sbr_upper.h"

namespace srpss_audio {

namespace {

Reason otherKind() { return unsupported("This kind of AAC is not supported."); }
Reason otherSpeakers() { return unsupported("The file's arrangement of speakers is not supported."); }

// What a packet consists of.
enum Element : uint32_t { Single = 0, Pair = 1, Coupling = 2, Subwoofer = 3, Data = 4, Program = 5, Fill = 6, End = 7 };

// What a packet says about the upper half of an element's sound, not read yet.
struct UpperBits {
    Bits in; // behind the four bits that say what it is
    uint64_t end;
    bool checked;
};

// An element with sound in it, and its speakers.
struct Place {
    uint8_t kind;
    uint32_t speakers[2];
    uint8_t tag = 0; // the number the element carries, where a file says it
    bool filled = false;
    std::optional<UpperBits> upper {};
};

constexpr Place kCenter { Single, { FrontCenter } }, kRear { Single, { BackCenter } }, kLow { Subwoofer, { LowFrequency } },
    kFront { Pair, { FrontLeft, FrontRight } }, kInner { Pair, { FrontLeftOfCenter, FrontRightOfCenter } },
    kSide { Pair, { SideLeft, SideRight } }, kBack { Pair, { BackLeft, BackRight } };

// The arrangements that have a number.
std::vector<Place> arrangement(uint32_t number)
{
    switch (number) {
    case 1: return { kCenter };
    case 2: return { kFront };
    case 3: return { kCenter, kFront };
    case 4: return { kCenter, kFront, kRear };
    case 5: return { kCenter, kFront, kBack };
    case 6: return { kCenter, kFront, kBack, kLow };
    case 7: return { kCenter, kInner, kFront, kBack, kLow };
    case 11: return { kCenter, kFront, kSide, kRear, kLow };
    case 12: return { kCenter, kFront, kSide, kBack, kLow };
    default: return {};
    }
}

class AacCodec final : public Codec {
public:
    // The setup: 1 if the packets have ADTS headers, two bytes with the length of the description, the description, and the
    // first five packets.
    Reason open(Contents &contents) override
    {
        const std::vector<uint8_t> &setup = contents.setup;
        const size_t size = setup.size() >= 3 ? be16(setup.data() + 1) : 0;
        if (size < 2 || setup.size() < 3 + size)
            return damaged("The description of the sound is damaged.");
        framed_ = setup[0] == 1;
        Bits in(setup.data() + 3, size);
        if (Reason reason = readDescription(in); reason.failed())
            return reason;
        if (Reason reason = lookAt(setup, 3 + size); reason.failed())
            return reason;
        reset();
        opened_ = true;
        // FAAC tells its delay nowhere, but writes its name into its first packet.
        static constexpr char kFaac[] = "libfaac";
        if (std::search(setup.begin() + ptrdiff_t(3 + size), setup.end(), kFaac, kFaac + 7) != setup.end()) {
            contents.delay += span();
            contents.frames = std::max<int64_t>(contents.frames - span(), 0);
        }
        contents.doubled = span() > kAacFrames;
        contents.narrow = second_;
        contents.late = high_ ? (kSbrDelay + 6 * kSbrBands) * span() / (2 * kAacFrames) : 0;
        const uint32_t layout = second_ ? FrontLeft | FrontRight : layout_;
        contents.format = { contents.doubled ? 2 * rate_ : rate_, uint32_t(std::popcount(layout)), layout, SampleType::F32, 32, false };
        return {};
    }

    void reset() override
    {
        for (AacFilterbank &bank : banks_)
            bank.reset();
        for (SbrElement &upper : uppers_)
            upper.reset();
        lost_ = leaning();
    }

    Reason decode(const Packet &packet, Block &block) override
    {
        if (packet.fresh)
            reset();
        block.hollow = lost_ > 0 && packet.frame > 0; // it leans on a packet that was not there
        Reason reason = unpack(packet, block);
        if (opened_ && reason.fault == Fault::Unsupported) // damage can look like anything
            reason = damagedHere();
        lost_ = reason.failed() ? leaning() : packet.frame > 0 ? lost_ - std::min(lost_, partsOf(packet)) : 0;
        if (reason.failed() || block.hollow)
            block.frames = 0;
        if (opened_ && !reason.failed()) {
            unexpected_.note(!high_ && said_ == Said::Nothing
                             && std::any_of(places_.begin(), places_.end(), [](const Place &place) { return place.upper.has_value(); }));
            later_.note(!second_ && isSpatial());
        }
        return reason;
    }

    int64_t span(const uint8_t *, size_t n, int64_t &) const override { return n > 0 ? span() : -1; }
    // An upper half's levels may be told as differences to the packet before, and encoders begin anew every second or two: the
    // furthest packet of the published files needs 38 before it. The filter that takes out the lower half's own tones has
    // forgotten where it began long before that.
    int64_t runUp() const override { return high_ ? 48 * span() : span(); }
    int64_t soft() const override { return span(); }
    Reason missing() const override
    {
        return later_.sure() ? unsupported("The file becomes HE-AAC v2 on its way. Of that both sides were played as one.")
            : unexpected_.sure() ? unsupported("The file becomes HE-AAC on its way. Of that only the lower half of the sound was played.")
                                 : Reason {};
    }

private:
    // Packets in a row that have what nobody expected when the file was opened. One alone may be damaged, two are believed.
    struct Unexpected {
        uint32_t packets = 0;
        void note(bool is) { packets = sure() ? packets : is ? packets + 1 : 0; }
        bool sure() const { return packets >= 2; }
    };

    // Frames of the finished sound that one packet gives.
    int64_t span() const { return high_ && !halved_ ? 2 * kAacFrames : kAacFrames; }
    // How many packets before a packet it needs to sound right. The filterbank of the whole sound is late by half a packet.
    uint32_t leaning() const { return high_ ? 2 : 1; }
    uint32_t partsOf(const Packet &packet) const { return framed_ && packet.data.size() > 6 ? (packet.data[6] & 3) + 1u : 1u; }

    // The first packets tell what the description does not: that there is an upper half, or even more than that, who the
    // speakers are, and whether this encoder leaves something behind the sound. One of them may be damaged and look like
    // anything, so a packet that can be read counts for more than one that would be refused, and an upper half has to be in two.
    // What is refused and what an encoder leaves behind is told by the first two alone: among more of them one that happens to
    // end where its sound ends would make damage of all the others.
    Reason lookAt(const std::vector<uint8_t> &setup, size_t at)
    {
        bool ends = false, leaves = false; // one of the two ends where its sound ends, or could be read but for what is behind it
        uint32_t all = 0, high = 0, spatial = 0;
        Reason refusal;
        high_ = said_ != Said::No;
        Packet packet;
        for (packet.fresh = true; at + 4 < setup.size(); packet.fresh = false, ++all) {
            Block block;
            const size_t size = std::min<size_t>(be32(setup.data() + at), setup.size() - at - 4);
            packet.data.assign(setup.begin() + ptrdiff_t(at + 4), setup.begin() + ptrdiff_t(at + 4 + size));
            at += 4 + size;
            const bool known = !places_.empty(), first = all < 2;
            Reason reason = decode(packet, block);
            ends = ends || (first && !reason.failed());
            if (reason.fault == Fault::Damaged) {
                exact_ = false;
                reason = decode(packet, block);
                leaves = leaves || (first && !reason.failed());
                exact_ = true;
            }
            if (reason.failed() && !known)
                places_.clear(), byTag_ = false;
            if (first && reason.fault == Fault::Unsupported)
                refusal = std::move(reason);
            else if (!reason.failed() && high_)
                high += hasUpper(), spatial += isSpatial();
            packet.frame += partsOf(packet) * span();
        }
        exact_ = ends || !leaves;
        if (refusal.failed() && !ends && !leaves)
            return refusal;
        const uint32_t enough = std::min(all, 2u);
        if (said_ == Said::Nothing && (high == 0 || high < enough))
            high_ = false;
        second_ = high_ && channels_.size() == 1 && (second_ || (spatial > 0 && spatial >= enough));
        if (!high_)
            uppers_.clear();
        return places_.empty() ? damaged("The beginning of the file is damaged.") : Reason {};
    }

    // Whether the packet that was read last could make two sides of the only channel: HE-AAC v2.
    bool isSpatial() const { return high_ && channels_.size() == 1 && uppers_[0].spatial(); }

    // Whether the packet that was read last has an upper half that makes sense, or one that has no header and came before the
    // first: that one nobody can read.
    bool hasUpper() const
    {
        for (size_t i = 0; i < places_.size(); ++i)
            if (const std::optional<UpperBits> &upper = places_[i].upper) {
                Bits in = upper->in;
                in.skip(upper->checked ? 10 : 0);
                if (uppers_[i].there() || (!uppers_[i].begun() && !in.read(1)))
                    return true;
            }
        return false;
    }

    Reason unpack(const Packet &packet, Block &block)
    {
        const uint8_t *p = packet.data.data();
        size_t size = packet.data.size(), head = 0;
        const uint32_t parts = partsOf(packet);
        bool checked = false;
        if (framed_) {
            if (size < 9)
                return damagedHere();
            checked = !(p[1] & 1);
            head = 7 + (checked ? 2 * parts : 0); // with a checksum also the places of the other parts
        }
        for (uint32_t part = 0; part < parts; ++part) {
            if (size <= head)
                return damagedHere();
            p += head, size -= head;
            Bits in(p, size);
            if (Reason reason = readElements(in, (uint64_t(packet.frame) + part + 1) << 8); reason.failed())
                return reason;
            head = in.bytes() + (checked && parts > 1 ? 2 : 0);
            const bool whole = head <= size && Bits(p + head, size - head).done(); // nothing is left over
            if (part + 1 == parts && !whole && exact_)
                return damagedHere();
            // Only now: an upper half's header holds until another one comes.
            play(block, part, parts, packet.frame / span() + part);
        }
        return {};
    }

    Reason readDescription(Bits &in)
    {
        const auto readKind = [&in] {
            const uint32_t kind = in.read(5);
            return kind == 31 ? 32 + in.read(6) : kind;
        };
        const auto readRate = [&in] {
            const uint32_t code = in.read(4);
            return code == 15 ? in.read(24) : code < std::size(kAacRates) ? kAacRates[code].rate : 0;
        };
        const auto sayHigh = [&] { // the whole sound's rate follows, which is twice this one or the same
            said_ = Said::Yes;
            halved_ = readRate() == rate_;
        };
        uint32_t kind = readKind();
        rate_ = readRate();
        const uint32_t speakers = in.read(4);
        second_ = kind == 29;
        if (kind == 5 || kind == 29) {
            sayHigh();
            kind = readKind();
        }
        if (kind != 2)
            return otherKind();
        if (rate_ < kLeastRate || rate_ > kMostRate)
            return damaged("The description of the sound is damaged.");
        if (in.read(1)) // packets of 960 frames, for digital radio
            return otherKind();
        if (in.read(1))
            in.skip(14);
        in.skip(1);
        bands_ = AacBands(rate_);
        Reason reason;
        if (speakers > 0)
            reason = use(arrangement(speakers));
        else if (!framed_)
            reason = useProgram(in);
        // Older players skip what follows and play the dull base.
        if (!reason.failed() && said_ == Said::Nothing && in.read(11) == 0x2B7 && readKind() == 5) {
            said_ = Said::No;
            if (in.read(1)) {
                sayHigh();
                second_ = in.read(11) == 0x548 && in.read(1);
                makeUppers();
            }
        }
        return reason;
    }

    // Which elements there are and where they are heard, for arrangements without a number. False: damaged.
    static bool readProgram(Bits &in, std::vector<Place> &places)
    {
        in.skip(4 + 2 + 4);
        uint32_t counts[3];
        for (uint32_t &count : counts)
            count = in.read(4);
        const uint32_t subwoofers = in.read(2), others = in.read(3), couplings = in.read(4);
        in.skip(in.read(1) * 4); // how to mix it down
        in.skip(in.read(1) * 4);
        in.skip(in.read(1) * 3);
        std::vector<Place> row[3];
        for (uint32_t side = 0; side < 3; ++side)
            for (uint32_t i = 0; i < counts[side]; ++i) {
                const auto kind = uint8_t(in.read(1) ? Pair : Single);
                row[side].push_back({ kind, {}, uint8_t(in.read(4)) });
            }
        for (uint32_t i = 0; i < subwoofers; ++i)
            places.push_back({ Subwoofer, { LowFrequency }, uint8_t(in.read(4)) });
        in.skip(uint64_t(others) * 4 + uint64_t(couplings) * 5);
        in.align();
        in.skip(uint64_t(in.read(8)) * 8);
        // In each row they come from the middle outwards. Two pairs behind the listener: the first is at the sides.
        const auto pairs = [&row](uint32_t side) {
            return std::count_if(row[side].begin(), row[side].end(), [](const Place &place) { return place.kind == Pair; });
        };
        const bool twoInFront = pairs(0) == 2, twoBehind = pairs(2) == 2 && row[1].empty();
        for (uint32_t side = 0; side < 3; ++side) {
            uint32_t pair = 0;
            for (Place place : row[side]) {
                const Place &like = place.kind == Single ? (side == 0 ? kCenter : kRear)
                    : side == 0 ? (twoInFront && pair++ == 0 ? kInner : kFront)
                    : side == 1 || (twoBehind && pair++ == 0) ? kSide : kBack;
                std::copy_n(like.speakers, 2, place.speakers);
                places.push_back(place);
            }
        }
        return !in.past();
    }

    Reason useProgram(Bits &in)
    {
        std::vector<Place> places;
        if (!readProgram(in, places))
            return damaged("The description of the sound is damaged.");
        byTag_ = true;
        return use(std::move(places));
    }

    Reason use(std::vector<Place> places)
    {
        uint32_t layout = 0;
        bool twice = places.empty();
        for (const Place &place : places)
            for (const uint32_t speaker : place.speakers) {
                twice = twice || (layout & speaker);
                layout |= speaker;
            }
        if (twice)
            return otherSpeakers();
        places_ = std::move(places);
        layout_ = layout;
        channels_.resize(size_t(std::popcount(layout)));
        banks_.resize(channels_.size());
        makeUppers();
        return {};
    }

    void makeUppers()
    {
        uppers_.clear();
        for (const Place &place : places_)
            uppers_.emplace_back(2 * rate_, place.kind == Pair ? 2u : 1u, halved_);
    }

    uint32_t channelOf(uint32_t speaker) const { return uint32_t(std::popcount(layout_ & (speaker - 1))); }

    // One packet's elements, up to the spectrum of every channel. What it says of their upper halves is kept: it counts only
    // where the rest of the packet makes sense.
    Reason readElements(Bits &in, uint64_t seed)
    {
        Place *before = nullptr; // the element that was read last
        for (Place &place : places_)
            place.filled = false, place.upper = {};
        for (;;) {
            const uint32_t kind = in.read(3);
            if (in.past())
                return damagedHere();
            if (kind == End) {
                in.align();
                const bool all = std::all_of(places_.begin(), places_.end(), [](const Place &place) { return place.filled; });
                return !all || places_.empty() ? damagedHere() : Reason {};
            }
            if (kind == Coupling)
                return otherKind();
            if (kind == Fill) {
                uint32_t count = in.read(4);
                count += count == 15 ? in.read(8) - 1 : 0;
                const uint32_t what = count > 0 ? in.peek(4) : 0;
                if (before && (what == 13 || what == 14)) { // the upper half of HE-AAC's sound, the second with a checksum
                    before->upper = { in, in.at() + uint64_t(count) * 8, what == 14 };
                    before->upper->in.skip(4);
                }
                in.skip(uint64_t(count) * 8);
            } else if (kind == Data) {
                in.skip(4);
                const bool aligned = in.read(1) != 0;
                uint32_t count = in.read(8);
                count += count == 255 ? in.read(8) : 0;
                if (aligned)
                    in.align();
                in.skip(uint64_t(count) * 8);
            } else if (kind == Program) {
                // Once the speakers are known it is only a repetition, for those who begin to listen in the middle.
                std::vector<Place> again;
                if (!places_.empty())
                    readProgram(in, again);
                else if (Reason reason = useProgram(in); reason.failed())
                    return reason;
            } else {
                const uint32_t tag = in.read(4);
                const auto place = std::find_if(places_.begin(), places_.end(), [&](const Place &one) {
                    return one.kind == kind && !one.filled && (!byTag_ || one.tag == tag);
                });
                if (place == places_.end())
                    return damagedHere();
                place->filled = true;
                before = &*place;
                AacChannel &one = channels_[channelOf(place->speakers[0])];
                seed += 2;
                if (kind == Pair ? !readPair(in, one, channels_[channelOf(place->speakers[1])], seed) : !readSingle(in, one, seed))
                    return damagedHere();
            }
        }
    }

    bool readSingle(Bits &in, AacChannel &one, uint64_t seed)
    {
        if (!one.read(in, bands_, nullptr) || usesPlaces(one))
            return false;
        one.addNoise(bands_, seed);
        one.shape();
        return true;
    }

    bool readPair(Bits &in, AacChannel &left, AacChannel &right, uint64_t seed)
    {
        const bool common = in.read(1) != 0;
        AacWindows windows;
        uint32_t mode = 0; // 0: no band is mixed, 1: they are told one by one, 2: all are
        bool mixed[8][kAacMostBands] = {};
        if (common) {
            if (!windows.read(in, bands_) || (mode = in.read(2)) == 3)
                return false;
            for (uint32_t group = 0; group < windows.groups; ++group)
                for (uint32_t band = 0; band < windows.bands; ++band)
                    mixed[group][band] = mode == 2 || (mode == 1 && in.read(1));
        }
        const AacWindows *const shared = common ? &windows : nullptr;
        if (!left.read(in, bands_, shared) || !right.read(in, bands_, shared) || usesPlaces(left)
            || (!common && usesPlaces(right) && left.windows.isShort() != right.windows.isShort()))
            return false;
        left.addNoise(bands_, seed);
        right.addNoise(bands_, seed + 1);
        right.eachBand(bands_, [&](uint32_t group, uint32_t band, uint32_t at, uint32_t end) {
            const uint8_t book = right.books[group][band];
            const bool mix = mixed[group][band];
            double *const l = left.spectrum, *const r = right.spectrum;
            if (book >= AacChannel::Against) { // one sound for both, somewhere between the two speakers
                const double sign = (book == AacChannel::With) == (mix && mode == 1) ? -1 : 1;
                const double level = sign * std::exp2(-0.25 * right.factors[group][band]);
                for (; at < end; ++at)
                    r[at] = l[at] * level;
            } else if (mix && book == AacChannel::Noise && left.books[group][band] == AacChannel::Noise) { // the same noise
                const double level = std::exp2(0.25 * (right.factors[group][band] - left.factors[group][band]));
                for (; at < end; ++at)
                    r[at] = l[at] * level;
            } else if (mix && book < AacChannel::Noise && left.books[group][band] < AacChannel::Noise) { // middle and side
                for (; at < end; ++at) {
                    const double side = r[at];
                    r[at] = l[at] - side;
                    l[at] += side;
                }
            }
        });
        left.shape();
        right.shape();
        return true;
    }

    // Whether some band is only told as a place between two speakers. Only the right one of a pair can have that.
    static bool usesPlaces(const AacChannel &channel)
    {
        for (uint32_t group = 0; group < channel.windows.groups; ++group)
            for (uint32_t band = 0; band < channel.windows.bands; ++band)
                if (channel.books[group][band] >= AacChannel::Against)
                    return true;
        return false;
    }

    // Spectra become sound. `number`: which packet of the song it is.
    void play(Block &block, uint32_t part, uint32_t parts, int64_t number)
    {
        for (size_t place = 0; high_ && place < places_.size(); ++place) {
            const std::optional<UpperBits> &upper = places_[place].upper;
            uppers_[place].read(number, upper ? &upper->in : nullptr, upper ? upper->end : 0, upper && upper->checked);
        }
        if (!opened_)
            return; // the first packets are only looked at
        const auto count = second_ ? 2 : uint32_t(channels_.size()), frames = uint32_t(span());
        float *const to = block.room<float>(parts * frames, count) + size_t(part) * frames * count;
        double sound[kAacFrames], whole[2][2 * kAacFrames];
        for (size_t place = 0; place < places_.size(); ++place)
            for (uint32_t side = 0; side < (places_[place].kind == Pair ? 2u : 1u); ++side) {
                const uint32_t c = channelOf(places_[place].speakers[side]);
                const AacWindows &windows = channels_[c].windows;
                banks_[c].run(channels_[c].spectrum, windows.blocks, windows.kbd, sound);
                if (second_)
                    uppers_[place].runPlaced(sound, whole[0], whole[1]);
                else if (high_)
                    uppers_[place].run(side, sound, whole[0]);
                for (uint32_t out = c; out < (second_ ? count : c + 1); ++out) {
                    const double *const from = high_ ? whole[out - c] : sound;
                    for (uint32_t i = 0; i < frames; ++i)
                        to[size_t(i) * count + out] = float(from[i]);
                }
            }
    }

    bool framed_ = false; // the packets have headers
    enum class Said : uint8_t { Nothing, No, Yes } said_ = Said::Nothing; // by the description: whether there is an upper half
    bool high_ = false;   // there is one
    bool halved_ = false; // and it does not double the rate, because the file says so
    bool second_ = false; // the file is of the second version: its only channel stands for two sides, and both are played
    Unexpected unexpected_, later_; // an upper half where there was none, and the second version where the first was
    uint32_t rate_ = 0, layout_ = 0; // the rate of the lower half
    AacBands bands_ { 44100 };
    std::vector<Place> places_;
    bool byTag_ = false; // elements are found by their number; otherwise they come in the order of the places
    std::vector<AacChannel> channels_;
    std::vector<AacFilterbank> banks_;
    std::vector<SbrElement> uppers_; // of each place
    uint32_t lost_ = 1;   // of the packets that the next one leans on
    bool opened_ = false;
    bool exact_ = true;   // packets end where their sound ends
};

} // namespace

std::unique_ptr<Codec> makeAacCodec() { return std::make_unique<AacCodec>(); }

} // namespace srpss_audio
