// srpss_audio_null_sink --scratch DIR [--json FILE]
// The whole player on a real sound server that leads nowhere, on GitHub's own Linux machines and nowhere else: it refuses
// every other place before it does anything (guard.h). It starts a PulseAudio server of its own, on a socket in its own
// folder, whose only sink is a null sink, speaks to that socket and to no other, and before every stream it asks what the
// server can play on. What the sink was given is read back from its monitor and compared number by number.
// Not part of srpss_audio_tests or of the module. Only the workflow builds it, with SRPSS_AUDIO_NULL_SINK.
#include <signal.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#include <pulse/pulseaudio.h>
#include <pulse/simple.h>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <mutex>
#include <thread>

#include "../../src/device/device_output.h"
#include "../../src/device/pulse.h"
#include "../../src/device/road.h"
#include "../event_view.h"
#include "../player.h"
#include "../ring_view.h"
#include "guard.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000, kFade = 1440;
using Phase = State::Phase;
using Frames = std::vector<float>; // two channels

[[noreturn]] void refuse(const std::string &why)
{
    std::fprintf(stderr, "The null-sink program does not run: %s.\n", why.c_str());
    std::fflush(stderr);
    std::_Exit(3);
}

std::string variable(const char *name)
{
    const char *const value = std::getenv(name);
    return value ? value : "";
}

Place here()
{
    std::string kernel;
    std::getline(std::ifstream("/proc/sys/kernel/osrelease"), kernel);
    struct stat found {};
    return { variable("GITHUB_ACTIONS"), variable("RUNNER_ENVIRONMENT"), kernel, variable("WSL_DISTRO_NAME"),
             stat("/mnt/wslg", &found) == 0 };
}

template <typename Happened>
bool within(double seconds, Happened happened)
{
    const auto end = std::chrono::steady_clock::now() + std::chrono::duration<double>(seconds);
    while (!happened()) {
        if (std::chrono::steady_clock::now() > end)
            return false;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    return true;
}

void rest(double seconds) { std::this_thread::sleep_for(std::chrono::duration<double>(seconds)); }

// A sound server of our own in a folder of its own.
class Server {
public:
    Server()
    {
        std::string folder = "/tmp/srpss_null_sink_XXXXXX"; // short: a socket's name may not be long
        if (!mkdtemp(folder.data()))
            fail(__FILE__, __LINE__, "no folder for the server");
        folder_ = folder;
        begin();
    }
    ~Server() { end(); }

    std::string name() const { return "unix:" + folder_ + "/socket"; }

    void begin()
    {
        const std::string path = folder_ + "/socket";
        unlink(path.c_str()); // of a server before this one
        const std::string socket = "module-native-protocol-unix auth-anonymous=1 socket=" + path;
        // Without rewinds: when a stream begins, the sink would take back the silence it has mixed ahead. Its monitor has given
        // that away already, and so would leave out as much of the song's beginning.
        const std::string sink = std::string("module-null-sink norewinds=1 format=float32le rate=48000 channels=2 sink_name=") + kNullSink;
        process_ = fork();
        if (process_ == 0) {
            for (const char *own : { "HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "PULSE_RUNTIME_PATH", "PULSE_STATE_PATH" })
                setenv(own, folder_.c_str(), 1);
            execlp("pulseaudio", "pulseaudio", "-n", "--daemonize=no", "--use-pid-file=no", "--exit-idle-time=-1",
                   "--high-priority=no", "--realtime=no", "--log-target=stderr", "--load", socket.c_str(), "--load", sink.c_str(),
                   static_cast<char *>(nullptr));
            std::_Exit(127);
        }
        CHECK(process_ > 0);
        CHECK(within(10, [&] { return access(path.c_str(), F_OK) == 0; }));
        rest(0.3); // the sink comes right after the socket
    }
    void end()
    {
        if (process_ <= 0)
            return;
        kill(process_, SIGTERM);
        waitpid(process_, nullptr, 0);
        process_ = 0;
    }

private:
    std::string folder_;
    pid_t process_ = 0;
};

// The server's devices, and nobody hears them. That is made sure of before every stream.
class Nowhere final : public Devices {
public:
    explicit Nowhere(const std::string &server, const Program &program = {}) : devices_(pulseDevices(server, program))
    {
        CHECK(devices_ != nullptr);
    }

    bool needsConsent() const override { return false; }
    Answer list(std::vector<Endpoint> &all) override { return devices_->list(all); }
    std::string standard() override { return devices_->standard(); }
    bool present(const std::string &device) override { return devices_->present(device); }
    Answer bypasses(const std::string &device) override { return devices_->bypasses(device); }
    Answer mix(const std::string &device, bool raw, Format &format) override { return devices_->mix(device, raw, format); }
    bool worn(const std::string &device) override { return devices_->worn(device); }
    Answer takes(const Setup &setup) override { return devices_->takes(setup); }
    Answer open(const Setup &setup, std::unique_ptr<Stream> &stream) override
    {
        std::vector<Endpoint> sinks;
        devices_->list(sinks);
        if (const std::string why = refusedSinks(sinks); !why.empty())
            refuse(why);
        return devices_->open(setup, stream);
    }
    void watch(Bell *bell) override { devices_->watch(bell); }
    uint32_t changes() const override { return devices_->changes(); }
    int64_t now() const override { return devices_->now(); }
    void enter() override { devices_->enter(); }
    void leave() override { devices_->leave(); }

private:
    const std::unique_ptr<Devices> devices_;
};

struct Live : PlayerOf<DeviceOutput> {
    explicit Live(const Server &server, const Program &program = {}) : PlayerOf(std::make_unique<Nowhere>(server.name(), program)) { }

    bool phase(Phase wanted, double seconds)
    {
        return within(seconds, [&] { return state().phase == wanted; });
    }
    int64_t place()
    {
        const State now = state();
        return now.where(now.clock.at(output.now())).frame;
    }
};

// Everything the null sink is given, from its monitor.
class Recorder {
public:
    explicit Recorder(const Server &server)
    {
        const pa_sample_spec spec { PA_SAMPLE_FLOAT32LE, uint32_t(kSecond), 2 };
        const pa_buffer_attr small { UINT32_MAX, UINT32_MAX, UINT32_MAX, UINT32_MAX, uint32_t(kSecond / 100 * 8) };
        const std::string monitor = std::string(kNullSink) + ".monitor";
        stream_ = pa_simple_new(server.name().c_str(), "srpss null sink", PA_STREAM_RECORD, monitor.c_str(), "monitor", &spec, nullptr,
                                &small, nullptr);
        CHECK(stream_ != nullptr);
        thread_ = std::thread([this] { run(); });
        CHECK(within(5, [this] { return !taken(false).empty(); }));
    }
    ~Recorder()
    {
        ends_.store(true);
        thread_.join();
        pa_simple_free(stream_);
    }

    Frames taken(bool all = true)
    {
        std::lock_guard lock(mutex_);
        return all ? frames_ : Frames(frames_.begin(), frames_.begin() + ptrdiff_t(std::min<size_t>(frames_.size(), 2)));
    }

private:
    void run()
    {
        Frames piece(size_t(kSecond / 100 * 2));
        while (!ends_.load() && pa_simple_read(stream_, piece.data(), piece.size() * sizeof(float), nullptr) == 0) {
            std::lock_guard lock(mutex_);
            frames_.insert(frames_.end(), piece.begin(), piece.end());
        }
    }

    pa_simple *stream_ = nullptr;
    std::mutex mutex_;
    Frames frames_;
    std::atomic<bool> ends_ { false };
    std::thread thread_;
};

// The frames that are not silent. Where the server waited for us there is silence in between, counted in `holes`.
Frames sounding(const Frames &all, int *holes = nullptr)
{
    Frames out;
    bool silent = false;
    for (size_t i = 0; i < all.size(); i += 2) {
        if (all[i] == 0.0f && all[i + 1] == 0.0f) {
            silent = true;
            continue;
        }
        if (holes && silent && !out.empty())
            ++*holes;
        silent = false;
        out.push_back(all[i]);
        out.push_back(all[i + 1]);
    }
    return out;
}

Frames floatsOf(const Sound &sound)
{
    Frames all;
    for (const int32_t sample : sound.samples)
        all.push_back(float(double(sample) / std::ldexp(1.0, int(sound.bits) - 1)));
    return all;
}

// Which pieces of the song `got` is made of, from its frame `from` on. For whoever reads why a test has failed.
std::string pieces(const Frames &got, const Frames &song, int64_t from)
{
    std::string told;
    for (size_t i = size_t(from) * 2; i < got.size() && told.size() < 400;) {
        const auto wanted = got.begin() + ptrdiff_t(i);
        const auto found = std::search(song.begin(), song.end(), wanted, wanted + ptrdiff_t(std::min<size_t>(got.size() - i, 16)));
        if (found == song.end())
            return told + " something else from " + std::to_string(i / 2);
        const auto end = std::mismatch(wanted, got.end(), found, song.end());
        told += " " + std::to_string((found - song.begin()) / 2) + " to " + std::to_string((end.second - song.begin()) / 2) + ",";
        i = size_t(end.first - got.begin());
    }
    return told;
}

// `got` is `frames` frames of the song, from `frame` on. Its first ones may still fade in.
void checkSong(const Frames &got, const Frames &song, int64_t frame, int64_t frames, int64_t fades, const char *what)
{
    const bool whole = int64_t(got.size() / 2) == frames && size_t(frame + frames) * 2 <= song.size();
    if (!whole || !std::equal(got.begin() + ptrdiff_t(fades * 2), got.end(), song.begin() + ptrdiff_t((frame + fades) * 2)))
        fail(what, 0,
             std::to_string(got.size() / 2) + " frames came, " + std::to_string(frames) + " are due from frame " + std::to_string(frame)
                 + " on. They are, behind the fade," + pieces(got, song, fades));
}

} // namespace

TEST(a_real_server_is_given_every_number_of_the_song)
{
    const Server server;
    Recorder recorder(server);
    Live player(server);
    const Sound song = makeLoud(48000, 2, 16, 6 * kSecond);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    CHECK(player.phase(Phase::Playing, 5));
    CHECK(within(5, [&] { return player.place() > kSecond; }));
    // The song runs as fast as the computer's clock, which is the null sink's as well.
    const int64_t place = player.place(), time = player.output.now();
    rest(3);
    const double pace = double(player.place() - place) / (double(player.output.now() - time) * 1e-9) / double(kSecond);
    const State state = player.state();
    CHECK(player.phase(Phase::Ended, 10));
    CHECK(std::abs(pace - 1.0) < 0.01);
    CHECK(state.pure && state.open && state.output.ready && !state.output.trouble.failed());
    CHECK_SAME(state.output.device, std::string(kNullSink));
    CHECK(!state.output.raw && !state.output.effects.empty()); // no such way here, and it says so
    CHECK(state.given.rate == 48000 && state.given.type == SampleType::F32 && state.given.channels == 2);
    CHECK(state.output.delay > 5000000 && state.output.delay < 300000000);
    rest(0.3);
    int holes = 0;
    const Frames got = sounding(recorder.taken(), &holes), whole = sounding(floatsOf(song));
    checkSong(got, whole, 0, 6 * kSecond, 0, "the song");
    CHECK_SAME(player.state().breaches, uint64_t(0));
    note("from the thread that feeds it to the ear " + std::to_string(double(state.output.delay) * 1e-6) + " ms, pace "
         + std::to_string(pace) + ", gaps counted " + std::to_string(player.state().output.gaps) + ", heard " + std::to_string(holes));
}

// What the server's own mixer shows of whoever plays: each stream's program, its name and its kind, and its picture and identity where it says them.
std::string players(const Server &server)
{
    struct Asked {
        pa_threaded_mainloop *loop = pa_threaded_mainloop_new();
        std::string told;
    } asked;
    pa_context *const context = pa_context_new(pa_threaded_mainloop_get_api(asked.loop), "srpss null sink");
    CHECK(pa_context_connect(context, server.name().c_str(), PA_CONTEXT_NOAUTOSPAWN, nullptr) == 0);
    CHECK(pa_threaded_mainloop_start(asked.loop) == 0);
    const auto waited = [&](auto done) {
        return within(5, [&] {
            pa_threaded_mainloop_lock(asked.loop);
            const bool is = done();
            pa_threaded_mainloop_unlock(asked.loop);
            return is;
        });
    };
    CHECK(waited([&] { return pa_context_get_state(context) == PA_CONTEXT_READY; }));
    pa_threaded_mainloop_lock(asked.loop);
    pa_operation *const question = pa_context_get_sink_input_info_list(
        context,
        [](pa_context *, const pa_sink_input_info *info, int last, void *to) {
            if (last != 0 || !info)
                return;
            const char *const program = pa_proplist_gets(info->proplist, PA_PROP_APPLICATION_NAME);
            const char *const kind = pa_proplist_gets(info->proplist, PA_PROP_MEDIA_ROLE);
            static_cast<Asked *>(to)->told += std::string(program ? program : "nobody") + " plays " + info->name + " as "
                + (kind ? kind : "no kind");
            for (const char *const property : { PA_PROP_APPLICATION_ICON_NAME, PA_PROP_APPLICATION_ID })
                if (const char *const text = pa_proplist_gets(info->proplist, property))
                    static_cast<Asked *>(to)->told += std::string(", ") + text;
            static_cast<Asked *>(to)->told += ".";
        },
        &asked);
    pa_threaded_mainloop_unlock(asked.loop);
    CHECK(waited([&] { return pa_operation_get_state(question) == PA_OPERATION_DONE; }));
    pa_threaded_mainloop_lock(asked.loop);
    pa_operation_unref(question);
    pa_context_disconnect(context);
    pa_context_unref(context);
    pa_threaded_mainloop_unlock(asked.loop);
    pa_threaded_mainloop_stop(asked.loop);
    pa_threaded_mainloop_free(asked.loop);
    return asked.told;
}

// An app's short sound: its own road, its own name, and no music in the system's eyes. Its engine is ended as the app does it,
// as soon as the sound is told to be over, and with the time that a real one has for it (python_engine.cpp).
TEST(an_apps_sound_goes_to_a_real_server_at_its_volume_and_under_the_apps_name)
{
    const Server server;
    Recorder recorder(server);
    const Sound song = makeLoud(48000, 2, 16, 2 * kSecond);
    {
        Road road = appsRoad(std::make_unique<Nowhere>(server.name(), Program { "SRPSS", false }), 0.5);
        PlayerOf<DeviceOutput, 250> player(std::move(road.devices), std::nullopt, road.volume);
        player.track(makeWav(song), 1);
        player.send(Kind::Play);
        CHECK(within(5, [&] { return player.state().phase == Phase::Playing; }));
        rest(0.3);
        CHECK_SAME(players(server), std::string("SRPSS plays SRPSS as no kind."));
        CHECK(within(10, [&] { return player.state().phase == Phase::Ended; }));
        CHECK(!player.state().output.trouble.failed());
    }
    rest(0.3);
    Frames soft = floatsOf(song);
    for (float &sample : soft)
        sample *= 0.5f;
    checkSong(sounding(recorder.taken()), sounding(soft), 0, 2 * kSecond, 0, "the sound");

    for (const bool shows : { false, true }) {
        Live music(server, shows ? Program { "M\xC3\xBCsik", true, "srpss-picture", "org.srpss.Player" } : Program {});
        music.track(makeWav(song), 1);
        music.send(Kind::Play);
        CHECK(music.phase(Phase::Playing, 5));
        rest(0.3);
        CHECK_SAME(players(server), std::string(shows ? "M\xC3\xBCsik plays Music as music, srpss-picture, org.srpss.Player."
                                                      : "ShittyMusicPlayer plays Music as music."));
        CHECK_SAME(music.state().output.naming, std::string());
    }
}

// What a Visualizer gets while the song is really played: how old the clock is that it computes from, and how soon it sees
// that the sound has stopped. Beside it a host that asks for the state only when the event says so, and how far the place is
// that it computes from what it was told last.
TEST(the_ring_follows_a_real_server)
{
    const Server server;
    Live player(server);
    const Sound song = makeLoud(48000, 2, 16, 12 * kSecond);
    const Frames whole = floatsOf(song);
    player.ring(true);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    CHECK(within(5, [&] { return player.place() > kSecond / 2; }));
    State known = player.state();
    const View view(known.ring);
    int64_t oldest = 0, least = kNever, wrong = 0, looks = 0, told = 0;
    double furthest = 0; // frames
    const int64_t from = player.output.now(), wakes = int64_t(known.wakes);
    while (player.output.now() - from < 6000000000) {
        if (isSet(player.engine.event())) {
            known = player.state();
            ++told;
        }
        const int64_t time = player.output.now();
        const View::Header header = view.header();
        const int64_t place = header.place(time);
        oldest = std::max(oldest, player.output.now() - header.now.renewed);
        least = std::min(least, header.lane.written - place);
        furthest = std::max(furthest, std::abs(double(place - known.clock.at(time))));
        const std::vector<float> seen = view.heard(time, 1024);
        CHECK_SAME(seen.size(), size_t(2048));
        const int64_t first = view.header().place(time) - 1024;
        wrong += !std::equal(seen.begin(), seen.end(), whole.begin() + ptrdiff_t(first * 2)) && header.now.frame == view.header().now.frame;
        ++looks;
        std::this_thread::sleep_for(std::chrono::milliseconds(3));
    }
    const double minutes = double(player.output.now() - from) / 60e9;
    const double woken = double(int64_t(player.state().wakes) - wakes) / minutes;
    CHECK_SAME(wrong, int64_t(0));
    CHECK(least > kSecond / 4);
    CHECK(oldest < ring::kDeadAfter / 2);
    CHECK(furthest < 0.02 * double(kSecond));
    CHECK(told <= 6); // the clock finds the server's pace in the first seconds
    player.send(Kind::Pause);
    const int64_t asked = player.output.now();
    CHECK(within(2, [&] {
        const std::vector<float> seen = view.heard(player.output.now(), 64);
        return std::all_of(seen.begin(), seen.end(), [](float value) { return value == 0.0f; });
    }));
    const double silent = double(player.output.now() - asked) * 1e-6;
    CHECK(silent < 1000);
    CHECK_SAME(player.state().breaches, uint64_t(0));
    note(std::to_string(looks) + " looks: the clock was at most " + std::to_string(double(oldest) * 1e-6) + " ms old, "
         + std::to_string(double(least) / 48.0) + " ms lay ahead; silent " + std::to_string(silent)
         + " ms after the pause; a host was told " + std::to_string(told) + " times in six seconds, and its place was within "
         + std::to_string(furthest / 48.0) + " ms; all threads woke " + std::to_string(int64_t(woken)) + " times a minute");
}

TEST(a_real_server_is_let_go_in_a_long_pause_and_opened_again)
{
    const Server server;
    Recorder recorder(server);
    Live player(server);
    const Sound song = makeLoud(48000, 2, 16, 8 * kSecond);
    const Frames whole = floatsOf(song);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    CHECK(within(5, [&] { return player.place() > kSecond; }));
    player.send(Kind::Pause);
    rest(0.5);
    const int64_t stands = player.state().clock.until;
    CHECK_SAME(player.place(), stands);
    Frames until = sounding(recorder.taken());
    CHECK(std::abs(int64_t(until.size() / 2) - stands) <= 2); // the fade's last frame or two are silent
    until.resize(size_t(stands - kFade) * 2);
    checkSong(until, whole, 0, stands - kFade, 0, "until then");
    CHECK(within(5, [&] { return !player.state().open; }));
    rest(0.5); // the server's own news about the stream that has gone
    const uint64_t wakes = player.state().wakes;
    rest(1);
    CHECK_SAME(player.state().wakes, wakes);
    const size_t before = recorder.taken().size();
    player.send(Kind::Play);
    CHECK(player.phase(Phase::Ended, 15));
    rest(0.3);
    const Frames all = recorder.taken();
    // The fade begins with a silent frame, so what is heard first is the one behind it.
    const Frames got = sounding(Frames(all.begin() + ptrdiff_t(before), all.end()));
    checkSong(got, whole, stands + 1, 8 * kSecond - stands - 1, kFade, "going on");
}

TEST(a_real_server_that_goes_pauses_the_song_and_a_new_one_goes_on)
{
    Server server;
    Live player(server);
    const Sound song = makeLoud(48000, 2, 16, 20 * kSecond);
    player.track(makeWav(song), 1);
    player.send(Kind::Play);
    CHECK(within(5, [&] { return player.place() > kSecond; }));
    const int64_t before = player.place();
    server.end();
    CHECK(player.phase(Phase::Paused, 10));
    State state = player.state();
    CHECK(state.results.back().kind == Result::Kind::OutputFailed && state.results.back().reason.fault == Fault::Device);
    CHECK(!state.results.back().reason.text.empty() && state.output.trouble.failed());
    const int64_t place = player.place();
    CHECK(place > before - kSecond / 20 && place < before + kSecond / 2); // what it had taken and not played is played again
    server.begin();
    CHECK(within(10, [&] { return player.state().output.ready; })); // it is seen when it comes back
    CHECK(player.state().phase == Phase::Paused);
    Recorder recorder(server);
    player.send(Kind::Play);
    CHECK(within(5, [&] { return player.place() > place + 2 * kSecond; }));
    player.send(Kind::Stop);
    rest(0.5);
    const Frames got = sounding(recorder.taken());
    CHECK(int64_t(got.size()) > 3 * kSecond);
    checkSong(Frames(got.begin(), got.begin() + ptrdiff_t(3 * kSecond)), floatsOf(song), place + 1, 3 * kSecond / 2, kFade,
              "on the new server");
}

int main(int argc, char **argv)
{
    if (const std::string why = refusedPlace(here()); !why.empty())
        refuse(why);
    return test::program(argc, argv);
}
