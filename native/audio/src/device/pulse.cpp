// Linux' sound server through PulseAudio's client library, which PipeWire answers as well: its calls and what they answer,
// and nothing that could be decided elsewhere (device.h). The library is opened when it is first needed, so that the core
// loads on a system without it. No program is ever started for it.
#include "pulse.h"

#include <dlfcn.h>
#include <pthread.h>
#include <sched.h>
#include <sys/time.h>

#include <pulse/pulseaudio.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <climits>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

#include "../engine/bell.h"
#include "naming.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kBufferMs = 60;  // what lies between us and the ear, as far as the server can have it so
constexpr uint32_t kStepMs = 10;    // the least it asks for at once
constexpr uint32_t kRefillMs = 20;  // after a gap it goes on when so much is there, and leaves nothing out
constexpr int64_t kAskMs = 100;     // how often it is asked what it plays, once it has begun
constexpr int64_t kPatience = 2000; // milliseconds for any answer
constexpr int64_t kAgain = 5000;    // and between two looks for a server that is not there

#define SRPSS_PULSE(each)                                                                                                 \
    each(mainloop_new) each(mainloop_free) each(mainloop_get_api) each(mainloop_prepare) each(mainloop_poll)               \
    each(mainloop_dispatch) each(mainloop_wakeup) each(context_new_with_proplist) each(context_unref)                      \
    each(context_connect) each(context_disconnect) each(context_get_state) each(context_errno) each(context_subscribe)     \
    each(context_set_subscribe_callback) each(context_get_server_info) each(context_get_sink_info_by_name)                 \
    each(context_get_sink_info_list) each(operation_unref) each(operation_cancel) each(operation_get_state)                \
    each(proplist_new) each(proplist_free) each(proplist_sets) each(stream_new) each(stream_unref)                         \
    each(stream_connect_playback) each(stream_disconnect) each(stream_get_state) each(stream_get_buffer_attr)              \
    each(stream_writable_size) each(stream_write) each(stream_cork) each(stream_update_timing_info)                        \
    each(stream_get_timing_info)

struct Library {
#define SRPSS_MEMBER(name) decltype(&pa_##name) name = nullptr;
    SRPSS_PULSE(SRPSS_MEMBER)
#undef SRPSS_MEMBER

    bool load()
    {
        void *const file = dlopen("libpulse.so.0", RTLD_NOW | RTLD_LOCAL);
        bool whole = file != nullptr;
#define SRPSS_LOAD(name)                                                                                                  \
    name = whole ? reinterpret_cast<decltype(name)>(dlsym(file, "pa_" #name)) : nullptr;                                   \
    whole = whole && name;
        SRPSS_PULSE(SRPSS_LOAD)
#undef SRPSS_LOAD
        return whole;
    }
};

// Null: this system has none.
const Library *library()
{
    static Library found;
    static const bool whole = found.load();
    return whole ? &found : nullptr;
}

int64_t steady() // nanoseconds, CLOCK_MONOTONIC, as Python's perf_counter
{
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// What a server is told of a program when it connects.
class Properties final : public Nameplate {
public:
    Properties(const Library &pulse, pa_proplist *list) : pulse_(pulse), list_(list) { }
    bool name(const std::string &text) override
    {
        called = text.c_str();
        return true;
    }
    bool icon(const std::string &text) override { return pulse_.proplist_sets(list_, PA_PROP_APPLICATION_ICON_NAME, text.c_str()) >= 0; }
    bool group(const std::string &text) override { return pulse_.proplist_sets(list_, PA_PROP_APPLICATION_ID, text.c_str()) >= 0; }

    const char *called = nullptr; // it goes with the connection itself. None: the library takes the process's

private:
    const Library &pulse_;
    pa_proplist *const list_;
};

// One connection to the server. Whoever uses it moves it on; only wake() is for other threads.
class Link {
public:
    Link(const Library &pulse, const Program &program) : pulse_(pulse), loop_(pulse.mainloop_new())
    {
        pa_proplist *ours = pulse.proplist_new();
        if (program.music)
            pulse.proplist_sets(ours, PA_PROP_MEDIA_ROLE, "music");
        Properties plate(pulse, ours);
        named_ = introduce(plate, program);
        context_ = pulse.context_new_with_proplist(pulse.mainloop_get_api(loop_), plate.called, ours);
        pulse.proplist_free(ours);
    }
    ~Link()
    {
        pulse_.context_disconnect(context_);
        pulse_.context_unref(context_);
        pulse_.mainloop_free(loop_);
    }
    Link(const Link &) = delete;
    Link &operator=(const Link &) = delete;

    bool named() const { return named_; } // the server's library took all of what the program is called
    pa_context *context() const { return context_; }
    bool good() const { return PA_CONTEXT_IS_GOOD(pulse_.context_get_state(context_)); }

    bool connect(const std::string &server)
    {
        const char *const name = server.empty() ? nullptr : server.c_str();
        if (pulse_.context_connect(context_, name, PA_CONTEXT_NOAUTOSPAWN, nullptr) < 0)
            return false;
        until([this] { return !good() || pulse_.context_get_state(context_) == PA_CONTEXT_READY; });
        return pulse_.context_get_state(context_) == PA_CONTEXT_READY;
    }

    // Lets everything happen that is due, and waits for it as long as that. `stop`, set by another thread before wake(), ends
    // the wait. False: the connection is broken.
    bool turn(int64_t nanoseconds, const std::atomic<bool> &stop)
    {
        const int64_t most = std::min<int64_t>(nanoseconds / 1000 + 1, INT_MAX);
        if (pulse_.mainloop_prepare(loop_, nanoseconds < 0 ? -1 : int(most)) < 0)
            return false;
        if (stop.load())
            wake(); // it may have come just before, and preparing forgets it
        return pulse_.mainloop_poll(loop_) >= 0 && pulse_.mainloop_dispatch(loop_) >= 0;
    }
    void wake() { pulse_.mainloop_wakeup(loop_); }

    template <typename Happened>
    bool until(Happened happened)
    {
        static const std::atomic<bool> never { false };
        for (const int64_t end = steady() + kPatience * 1000000; !happened();)
            if (const int64_t left = end - steady(); left <= 0 || !turn(left, never))
                return false;
        return true;
    }
    // Whether the server has done it.
    bool finish(pa_operation *operation)
    {
        if (!operation)
            return false;
        until([&] { return pulse_.operation_get_state(operation) != PA_OPERATION_RUNNING || !good(); });
        const bool done = pulse_.operation_get_state(operation) == PA_OPERATION_DONE;
        if (!done)
            pulse_.operation_cancel(operation);
        pulse_.operation_unref(operation);
        return done;
    }

private:
    const Library &pulse_;
    pa_mainloop *const loop_;
    pa_context *context_ = nullptr;
    bool named_ = true;
};

// PulseAudio's names of our speakers, in the order of their bits.
constexpr pa_channel_position_t kPositions[] = {
    PA_CHANNEL_POSITION_FRONT_LEFT, PA_CHANNEL_POSITION_FRONT_RIGHT, PA_CHANNEL_POSITION_FRONT_CENTER, PA_CHANNEL_POSITION_LFE,
    PA_CHANNEL_POSITION_REAR_LEFT, PA_CHANNEL_POSITION_REAR_RIGHT, PA_CHANNEL_POSITION_FRONT_LEFT_OF_CENTER,
    PA_CHANNEL_POSITION_FRONT_RIGHT_OF_CENTER, PA_CHANNEL_POSITION_REAR_CENTER, PA_CHANNEL_POSITION_SIDE_LEFT,
    PA_CHANNEL_POSITION_SIDE_RIGHT
};

pa_channel_map mapOf(const Format &format)
{
    pa_channel_map map {};
    if (format.channels == 1) {
        map.channels = 1;
        map.map[0] = PA_CHANNEL_POSITION_MONO;
        return map;
    }
    for (size_t i = 0; i < std::size(kPositions); ++i)
        if (format.layout >> i & 1)
            map.map[map.channels++] = kPositions[i];
    return map;
}

// 0: it has speakers we have no name for.
uint32_t layoutOf(const pa_channel_map &map)
{
    if (map.channels == 1)
        return usualLayout(1);
    uint32_t layout = 0;
    for (size_t c = 0; c < map.channels; ++c) {
        const auto found = std::find(std::begin(kPositions), std::end(kPositions), map.map[c]);
        const uint32_t bit = found == std::end(kPositions) ? 0u : 1u << (found - std::begin(kPositions));
        if (bit == 0 || (layout & bit))
            return 0;
        layout |= bit;
    }
    return layout;
}

struct Sink {
    std::string id, name, port;
    pa_sample_spec spec {};
    pa_channel_map map {};
};

// What the sink itself takes, so that nothing is rounded behind us. It mixes for speakers we do not know by itself.
Format formatOf(const Sink &sink)
{
    Format format { sink.spec.rate, sink.map.channels, layoutOf(sink.map), SampleType::F32, 32, false };
    if (format.layout == 0) {
        format.channels = 2;
        format.layout = usualLayout(2);
    }
    switch (sink.spec.format) {
    case PA_SAMPLE_S16LE: format.type = SampleType::S16; format.bits = 16; break;
    case PA_SAMPLE_S24LE:
    case PA_SAMPLE_S24_32LE: format.type = SampleType::S32; format.bits = 24; break;
    case PA_SAMPLE_S32LE: format.type = SampleType::S32; break;
    default: break;
    }
    return format;
}

class PulseStream final : public Stream {
public:
    PulseStream(const Library &pulse, const Program &program) : pulse_(pulse), link_(pulse, program), name_(program.music ? "Music" : program.name) { }
    ~PulseStream() override
    {
        if (!stream_)
            return;
        pulse_.stream_disconnect(stream_);
        pulse_.stream_unref(stream_);
    }

    bool named() const override { return link_.named(); }

    Answer open(const std::string &server, const Setup &setup)
    {
        const Format &format = setup.format;
        rate_ = format.rate;
        frame_ = format.frameBytes();
        if (!link_.connect(server))
            return Answer::Failed;
        const pa_sample_spec spec { format.type == SampleType::S16   ? PA_SAMPLE_S16LE
                                        : format.type == SampleType::S32 ? PA_SAMPLE_S32LE
                                                                         : PA_SAMPLE_FLOAT32LE,
                                    format.rate, uint8_t(format.channels) };
        const pa_channel_map map = mapOf(format);
        stream_ = pulse_.stream_new(link_.context(), name_.c_str(), &spec, &map);
        if (!stream_)
            return Answer::Unfit;
        const auto bytes = [this](uint32_t ms) { return uint32_t(rate_ * ms / 1000 * frame_); };
        const pa_buffer_attr wish { UINT32_MAX, bytes(kBufferMs), bytes(kRefillMs), bytes(kStepMs), UINT32_MAX };
        // It stays on this device. When that goes, the stream ends, and nobody hears it from another one.
        const int flags = PA_STREAM_START_CORKED | PA_STREAM_DONT_MOVE | PA_STREAM_ADJUST_LATENCY;
        if (pulse_.stream_connect_playback(stream_, setup.device.c_str(), &wish, static_cast<pa_stream_flags_t>(flags), nullptr,
                                           nullptr) < 0)
            return refused();
        link_.until([this] { return pulse_.stream_get_state(stream_) != PA_STREAM_CREATING || !link_.good(); });
        if (pulse_.stream_get_state(stream_) != PA_STREAM_READY)
            return refused();
        const pa_buffer_attr *given = pulse_.stream_get_buffer_attr(stream_);
        if (!given || given->tlength < frame_)
            return Answer::Failed;
        block_ = holds_ = uint32_t(given->tlength / frame_);
        // Asked once now, it says how much the device itself keeps.
        if (link_.finish(pulse_.stream_update_timing_info(stream_, nullptr, nullptr)))
            if (const pa_timing_info *info = pulse_.stream_get_timing_info(stream_))
                holds_ += uint32_t(info->configured_sink_usec * rate_ / 1000000);
        return Answer::Done;
    }

    uint32_t block() const override { return block_; }
    uint32_t holds() const override { return holds_; }

    Answer room(uint32_t &frames) override
    {
        frames = 0;
        if (pulse_.stream_get_state(stream_) != PA_STREAM_READY)
            return Answer::Changed; // the server has ended it, or is gone: who asks finds out why
        const size_t bytes = pulse_.stream_writable_size(stream_);
        if (bytes == size_t(-1))
            return Answer::Failed;
        frames = uint32_t(bytes / frame_);
        return Answer::Done;
    }
    Answer write(const void *frames, uint32_t count) override
    {
        const int result = pulse_.stream_write(stream_, frames, count * frame_, nullptr, 0, PA_SEEK_RELATIVE);
        return result == 0 ? Answer::Done : Answer::Failed;
    }
    Answer start() override
    {
        pa_operation *const operation = pulse_.stream_cork(stream_, 0, nullptr, nullptr);
        if (!operation)
            return Answer::Failed;
        pulse_.operation_unref(operation); // nobody waits for it
        return Answer::Done;
    }
    void stop() override { } // what is left ends with the stream
    Answer wait(uint32_t ms) override
    {
        for (const int64_t end = steady() + int64_t(ms) * 1000000;;) {
            uint32_t frames = 0;
            if (woken_.exchange(false))
                return Answer::Woken;
            if (const Answer answer = room(frames); answer != Answer::Done || frames > 0)
                return answer;
            const int64_t left = end - steady();
            if (left <= 0)
                return Answer::Late;
            if (!link_.turn(left, woken_))
                return Answer::Failed;
        }
    }
    void wake() override
    {
        woken_.store(true);
        link_.wake();
    }
    Answer heard(Heard &last) override
    {
        if (const int64_t now = steady(); !asking_ && now - asked_ >= (report_.frame > 0 ? kAskMs * 1000000 : 0)) {
            pa_operation *const operation = pulse_.stream_update_timing_info(stream_, told, this);
            asking_ = operation != nullptr;
            asked_ = now;
            if (operation)
                pulse_.operation_unref(operation);
        }
        if (!fresh_)
            return Answer::Late;
        fresh_ = false;
        last = report_;
        return Answer::Done;
    }

private:
    // The server has said what it plays: what has left the stream's queue and is not in the device any more.
    static void told(pa_stream *, int success, void *stream)
    {
        auto &self = *static_cast<PulseStream *>(stream);
        self.asking_ = false;
        const pa_timing_info *const info = success ? self.pulse_.stream_get_timing_info(self.stream_) : nullptr;
        if (!info || info->read_index_corrupt)
            return;
        // It was so a moment ago. That moment is given on the wall's clock, which only counts for this short while.
        timeval wall {};
        gettimeofday(&wall, nullptr);
        const int64_t passed = int64_t(wall.tv_sec - info->timestamp.tv_sec) * 1000000 + (wall.tv_usec - info->timestamp.tv_usec);
        const int64_t age = std::clamp<int64_t>(info->synchronized_clocks ? passed : int64_t(info->transport_usec), 0, 1000000);
        self.report_ = { info->read_index / int64_t(self.frame_) - int64_t(info->sink_usec * self.rate_ / 1000000),
                         steady() - age * 1000 };
        self.fresh_ = true;
    }

    Answer refused() const
    {
        switch (pulse_.context_errno(link_.context())) {
        case PA_ERR_NOENTITY: return Answer::Gone;
        case PA_ERR_INVALID:
        case PA_ERR_NOTSUPPORTED: return Answer::Unfit;
        case PA_ERR_BUSY: return Answer::Busy;
        case PA_ERR_KILLED: return Answer::Changed;
        default: return Answer::Failed;
        }
    }

    const Library &pulse_;
    Link link_;
    const std::string name_;
    pa_stream *stream_ = nullptr;
    uint64_t rate_ = 0;
    size_t frame_ = 0;
    uint32_t block_ = 0, holds_ = 0;
    std::atomic<bool> woken_ { false };
    int64_t asked_ = 0;
    Heard report_;
    bool asking_ = false, fresh_ = false;
};

class PulseDevices final : public Devices {
public:
    PulseDevices(const Library &pulse, std::string server, Program program)
        : pulse_(pulse), server_(std::move(server)), program_(std::move(program))
    {
    }
    ~PulseDevices() override { watch(nullptr); }

    bool needsConsent() const override { return true; }

    Answer list(std::vector<Endpoint> &all) override
    {
        all.clear();
        for (const Sink &sink : sinks(nullptr))
            all.push_back({ sink.id, sink.name });
        return link_ ? Answer::Done : Answer::Off; // no server has answered
    }
    std::string standard() override
    {
        std::string name;
        ask([&](pa_context *context) {
            return pulse_.context_get_server_info(
                context,
                [](pa_context *, const pa_server_info *info, void *to) {
                    if (info && info->default_sink_name)
                        *static_cast<std::string *>(to) = info->default_sink_name;
                },
                &name);
        });
        return name == kNowhere ? std::string() : name;
    }
    bool present(const std::string &device) override { return !sinks(device.c_str()).empty(); }
    Answer bypasses(const std::string &) override { return Answer::Barred; } // effects are sinks of their own here
    Answer mix(const std::string &device, bool, Format &format) override
    {
        const std::vector<Sink> found = sinks(device.c_str());
        if (found.empty())
            return Answer::Gone;
        format = formatOf(found.front());
        return format.usable() ? Answer::Done : Answer::Unfit;
    }
    bool worn(const std::string &device) override
    {
        // One sink often has both, and changes over when something is plugged in or pulled out.
        const std::vector<Sink> found = sinks(device.c_str());
        std::string port = found.empty() ? std::string() : found.front().port;
        for (char &letter : port)
            letter = letter >= 'A' && letter <= 'Z' ? char(letter - 'A' + 'a') : letter;
        return port.find("headphone") != std::string::npos || port.find("headset") != std::string::npos;
    }
    Answer takes(const Setup &) override { return Answer::Barred; } // the server never steps aside
    Answer open(const Setup &setup, std::unique_ptr<Stream> &stream) override
    {
        if (setup.alone || setup.raw)
            return Answer::Barred;
        auto made = std::make_unique<PulseStream>(pulse_, program_);
        const Answer answer = made->open(server_, setup);
        if (answer == Answer::Done)
            stream = std::move(made);
        return answer;
    }

    void watch(Bell *bell) override
    {
        if (watcher_.joinable()) {
            {
                std::lock_guard lock(mutex_);
                ends_.store(true);
                if (watched_)
                    watched_->wake();
            }
            changed_.notify_all();
            watcher_.join();
            ends_.store(false);
        }
        if (bell)
            watcher_ = std::thread([this, bell] { listen(*bell); });
    }
    uint32_t changes() const override { return changes_.load(); }
    int64_t now() const override { return steady(); }
    void enter() override
    {
        // Not every system allows it to a program like this one. Then the thread stays as it is.
        sched_param how {};
        how.sched_priority = 10;
        pthread_setschedparam(pthread_self(), SCHED_RR | SCHED_RESET_ON_FORK, &how);
    }
    void leave() override
    {
        const sched_param how {};
        pthread_setschedparam(pthread_self(), SCHED_OTHER, &how);
    }

private:
    static constexpr const char *kNowhere = "auto_null"; // what a server has when there is no device at all

    // Puts a question to the server, and once more on a new connection if the old one has ended meanwhile.
    template <typename Question>
    bool ask(Question question)
    {
        for (int turn = 0; turn < 2; ++turn) {
            if (!link_) {
                link_ = std::make_unique<Link>(pulse_, program_);
                if (!link_->connect(server_)) {
                    link_.reset();
                    return false;
                }
            }
            if (link_->finish(question(link_->context())))
                return true;
            if (link_->good())
                return false;
            link_.reset();
        }
        return false;
    }

    // All of them, or the one of this name if it is there.
    std::vector<Sink> sinks(const char *name)
    {
        std::vector<Sink> all;
        const pa_sink_info_cb_t came = [](pa_context *, const pa_sink_info *info, int last, void *to) {
            if (last != 0 || !info || std::string(info->name) == kNowhere)
                return;
            Sink sink { info->name, info->description ? info->description : info->name,
                        info->active_port ? info->active_port->name : "", info->sample_spec, info->channel_map };
            static_cast<std::vector<Sink> *>(to)->push_back(std::move(sink));
        };
        ask([&](pa_context *context) {
            all.clear();
            return name ? pulse_.context_get_sink_info_by_name(context, name, came, &all)
                        : pulse_.context_get_sink_info_list(context, came, &all);
        });
        return all;
    }

    // The watcher's thread: it sleeps until the server has news.
    void listen(Bell &bell)
    {
        const auto shake = [&] {
            changes_.fetch_add(1);
            bell.ring();
        };
        for (;;) {
            bool news = false;
            Link link(pulse_, program_);
            {
                std::lock_guard lock(mutex_);
                watched_ = &link;
            }
            if (!ends_.load() && link.connect(server_)) {
                pulse_.context_set_subscribe_callback(
                    link.context(),
                    [](pa_context *, pa_subscription_event_type_t, uint32_t, void *to) { *static_cast<bool *>(to) = true; }, &news);
                const int what = PA_SUBSCRIPTION_MASK_SINK | PA_SUBSCRIPTION_MASK_SERVER;
                pa_operation *const wish = pulse_.context_subscribe(link.context(), static_cast<pa_subscription_mask_t>(what), nullptr, nullptr);
                if (link.finish(wish)) {
                    shake(); // what was asked before may be old by now
                    while (!ends_.load() && link.good() && link.turn(-1, ends_))
                        if (std::exchange(news, false))
                            shake();
                    shake(); // the server is gone, and its devices with it
                }
            }
            std::unique_lock lock(mutex_);
            watched_ = nullptr;
            if (changed_.wait_for(lock, std::chrono::milliseconds(kAgain), [this] { return ends_.load(); }))
                return;
        }
    }

    const Library &pulse_;
    const std::string server_;
    const Program program_;
    std::unique_ptr<Link> link_; // for questions, the control thread's

    std::thread watcher_;
    std::atomic<uint32_t> changes_ { 1 };
    std::atomic<bool> ends_ { false };
    std::mutex mutex_; // guards what follows
    std::condition_variable changed_;
    Link *watched_ = nullptr;
};

} // namespace

std::unique_ptr<Devices> pulseDevices(const std::string &server, const Program &program)
{
    const Library *const pulse = library();
    return pulse ? std::make_unique<PulseDevices>(*pulse, server, program) : nullptr;
}

std::unique_ptr<Devices> systemDevices(const Program &program) { return pulseDevices({}, program); }

} // namespace srpss_audio
