#pragma once

#include <cstddef>
#include <cstdint>
#include <type_traits>

namespace srpss_audio {

// The last step of one channel: a short predictor from its own last results and, in a pair, from the other channel's, and
// behind it a sum that slowly leaks. T is int32_t, or int64_t for 32 bit sound; its arithmetic wraps, as the encoder's.
template <typename T>
class ApePredictor {
public:
    void start() { *this = {}; }

    // `other`: the other channel's result this one may lean on, 0 for a channel that stands alone.
    int32_t next(T error, int32_t other, bool wide)
    {
        own_.add(result_);
        beside_.add(T(U(T(other)) - U(leak(other_))));
        other_ = other;
        const int64_t mine = own_.sum(), its = beside_.sum();
        const int64_t both = wide ? mine + (its >> 1) : int64_t(T(U(mine) + U(T(its) >> 1)));
        result_ = T(U(error) + U(both >> 10));
        if (error != 0) {
            const int32_t side = error > 0 ? 1 : -1;
            own_.learn(side), beside_.learn(side);
        }
        return summed();
    }

    // Before 3.95: every channel alone, and nothing counts as something.
    int32_t nextEarly(T error)
    {
        own_.add(result_);
        result_ = T(U(error) + U(T(own_.sum()) >> 9));
        if (error != 0)
            own_.learnEarly(error > 0 ? 1 : -1);
        return summed();
    }

private:
    using U = std::make_unsigned_t<T>;

    // Bit 31 counts as the sign, also where T has more bits.
    static bool isBelow(T value) { return ((value >> 31) & 1) != 0; }

    // The last number and the last differences, each with its weight.
    template <size_t N>
    struct Slopes {
        T value[N] = {};
        int32_t weight[N] = {};

        void add(T now)
        {
            for (size_t i = N - 1; i > 1; --i)
                value[i] = value[i - 1];
            value[1] = T(U(now) - U(value[0]));
            value[0] = now;
        }
        int64_t sum() const
        {
            uint64_t all = 0;
            for (size_t i = 0; i < N; ++i)
                all += uint64_t(int64_t(value[i])) * uint64_t(int64_t(weight[i]));
            return int64_t(all);
        }
        void learn(int32_t side)
        {
            for (size_t i = 0; i < N; ++i)
                weight[i] += value[i] == 0 ? 0 : isBelow(value[i]) ? -side : side;
        }
        void learnEarly(int32_t side)
        {
            for (size_t i = 0; i < N; ++i)
                weight[i] += isBelow(value[i]) ? -side : side;
        }
    };

    static T leak(int32_t last) { return T(U(T(last)) * 31) >> 5; }
    int32_t summed() { return last_ = int32_t(U(result_) + U(leak(last_))); }

    Slopes<4> own_ { {}, { 360, 317, -109, 98 } };
    Slopes<5> beside_;
    T result_ = 0;
    int32_t last_ = 0, other_ = 0;
};

} // namespace srpss_audio