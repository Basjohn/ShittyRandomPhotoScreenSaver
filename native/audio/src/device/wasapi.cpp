// Windows' sound devices (WASAPI): its calls and what they answer, and nothing that could be decided elsewhere (device.h).
// Everything is driven by the device's own event. Windows never converts anything for us: shared, a stream has exactly the
// format of its mixer.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <mmreg.h>
#include <objbase.h>
#include <propidl.h>

#include <audioclient.h>
#include <audiopolicy.h>
#include <avrt.h>
#include <mmdeviceapi.h>
#include <propsys.h>

#include <algorithm>
#include <atomic>
#include <bit>
#include <chrono>
#include <cstring>
#include <memory>
#include <mutex>
#include <utility>

#include "../engine/bell.h"
#include "device.h"
#include "naming.h"

namespace srpss_audio {

namespace {

constexpr REFERENCE_TIME kShared = 400000; // 40 ms: what lies between us and Windows' mixer
constexpr REFERENCE_TIME kAlone = 200000;  // 20 ms: each of the device's two blocks, where it lets us choose
constexpr GUID kNumbers = { 0, 0, 0x10, { 0x80, 0, 0, 0xAA, 0, 0x38, 0x9B, 0x71 } }; // its first part is the kind of number
constexpr PROPERTYKEY kName = { { 0xA45C254E, 0xDF1C, 0x4EFD, { 0x80, 0x20, 0x67, 0xD1, 0x46, 0xA8, 0x50, 0xE0 } }, 14 };
constexpr PROPERTYKEY kShape = { { 0x1DA5D803, 0xD492, 0x4EDD, { 0x8C, 0x23, 0xE0, 0xC0, 0xFF, 0xEE, 0x7F, 0x0E } }, 0 };
constexpr PROPERTYKEY kRaw = { { 0x8943B373, 0x388C, 0x4395, { 0xB5, 0x57, 0xBC, 0x6D, 0xBA, 0xFF, 0xAF, 0xDB } }, 2 };
constexpr PROPERTYKEY kDeviceFormat = { { 0xF19F064D, 0x082C, 0x4E27, { 0xBC, 0x73, 0x68, 0x82, 0xA1, 0xBB, 0x8E, 0x4C } }, 0 };

struct Release {
    void operator()(IUnknown *object) const { object->Release(); }
};
template <typename T>
using Com = std::unique_ptr<T, Release>;

struct Close {
    void operator()(HANDLE handle) const { CloseHandle(handle); }
};
using Event = std::unique_ptr<void, Close>;

struct FreeTask {
    void operator()(void *memory) const { CoTaskMemFree(memory); }
};
template <typename T>
using Task = std::unique_ptr<T, FreeTask>;

// What `ask` puts into the pointer it is given, owned.
template <typename T, typename Ask>
Com<T> got(Ask ask, HRESULT *result = nullptr)
{
    T *object = nullptr;
    const HRESULT answer = ask(&object);
    if (result)
        *result = answer;
    return Com<T>(SUCCEEDED(answer) ? object : nullptr);
}

bool same(const PROPERTYKEY &one, const PROPERTYKEY &other) { return one.pid == other.pid && IsEqualGUID(one.fmtid, other.fmtid); }

std::wstring wide(const std::string &text)
{
    const int length = MultiByteToWideChar(CP_UTF8, 0, text.data(), int(text.size()), nullptr, 0);
    std::wstring out(size_t(length), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, text.data(), int(text.size()), out.data(), length);
    return out;
}

// Windows' list of volumes, where each stream is an entry unless its group says otherwise.
class SessionPlate final : public Nameplate {
public:
    explicit SessionPlate(IAudioSessionControl &session) : session_(session) { }
    bool name(const std::string &text) override { return SUCCEEDED(session_.SetDisplayName(wide(text).c_str(), nullptr)); }
    bool icon(const std::string &text) override { return SUCCEEDED(session_.SetIconPath(wide(text).c_str(), nullptr)); }
    bool group(const std::string &text) override
    {
        GUID id {};
        return SUCCEEDED(CLSIDFromString(wide(text).c_str(), &id)) && SUCCEEDED(session_.SetGroupingParam(&id, nullptr));
    }

private:
    IAudioSessionControl &session_;
};

std::string narrow(const wchar_t *text)
{
    if (!text)
        return {};
    const int size = int(std::wcslen(text)), length = WideCharToMultiByte(CP_UTF8, 0, text, size, nullptr, 0, nullptr, nullptr);
    std::string out(size_t(length), '\0');
    WideCharToMultiByte(CP_UTF8, 0, text, size, out.data(), length, nullptr, nullptr);
    return out;
}

Answer answerTo(HRESULT result)
{
    switch (result) {
    case AUDCLNT_E_DEVICE_IN_USE: return Answer::Busy;
    case AUDCLNT_E_EXCLUSIVE_MODE_NOT_ALLOWED: return Answer::Barred;
    case AUDCLNT_E_UNSUPPORTED_FORMAT: return Answer::Unfit;
    case AUDCLNT_E_DEVICE_INVALIDATED: // gone, or its settings were changed: who asks finds out which
    case AUDCLNT_E_RESOURCES_INVALIDATED: return Answer::Changed;
    case AUDCLNT_E_SERVICE_NOT_RUNNING: return Answer::Off;
    default: return SUCCEEDED(result) ? Answer::Done : Answer::Failed;
    }
}

// Whether Windows' sound service runs. Its list of devices does not say so: with the service stopped it is still a success.
bool serves()
{
    const SC_HANDLE all = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT);
    const SC_HANDLE one = all ? OpenServiceW(all, L"Audiosrv", SERVICE_QUERY_STATUS) : nullptr;
    SERVICE_STATUS status {};
    const bool known = one && QueryServiceStatus(one, &status);
    if (one)
        CloseServiceHandle(one);
    if (all)
        CloseServiceHandle(all);
    return !known || status.dwCurrentState == SERVICE_RUNNING;
}

WAVEFORMATEXTENSIBLE described(const Setup &setup)
{
    const Format &format = setup.format;
    const uint32_t bytes = setup.packed ? 3 : sampleBytes(format.type);
    WAVEFORMATEXTENSIBLE wave {};
    wave.Format.wFormatTag = WAVE_FORMAT_EXTENSIBLE;
    wave.Format.nChannels = WORD(format.channels);
    wave.Format.nSamplesPerSec = format.rate;
    wave.Format.wBitsPerSample = WORD(bytes * 8);
    wave.Format.nBlockAlign = WORD(bytes * format.channels);
    wave.Format.nAvgBytesPerSec = format.rate * wave.Format.nBlockAlign;
    wave.Format.cbSize = WORD(sizeof(WAVEFORMATEXTENSIBLE) - sizeof(WAVEFORMATEX));
    wave.Samples.wValidBitsPerSample = WORD(format.bits);
    wave.dwChannelMask = format.layout;
    wave.SubFormat = kNumbers;
    wave.SubFormat.Data1 = format.type == SampleType::F32 ? WAVE_FORMAT_IEEE_FLOAT : WAVE_FORMAT_PCM;
    return wave;
}

// Some drivers know a plain format only by its old, short description. False: this one has none.
bool shorten(WAVEFORMATEXTENSIBLE &wave)
{
    if (wave.Format.nChannels > 2 || wave.Format.wBitsPerSample != wave.Samples.wValidBitsPerSample || wave.Format.cbSize == 0)
        return false;
    wave.Format.wFormatTag = WORD(wave.SubFormat.Data1);
    wave.Format.cbSize = 0;
    return true;
}

bool isFloat(const WAVEFORMATEX &wave)
{
    if (wave.wBitsPerSample != 32)
        return false;
    return wave.wFormatTag == WAVE_FORMAT_IEEE_FLOAT
        || (wave.wFormatTag == WAVE_FORMAT_EXTENSIBLE
            && reinterpret_cast<const WAVEFORMATEXTENSIBLE &>(wave).SubFormat.Data1 == WAVE_FORMAT_IEEE_FLOAT);
}

class WasapiStream final : public Stream {
public:
    WasapiStream(Com<IAudioClient> client, const Setup &setup)
        : client_(std::move(client)), alone_(setup.alone), rate_(setup.format.rate),
          frame_(setup.format.channels * (setup.packed ? 3 : sampleBytes(setup.format.type)))
    {
    }
    ~WasapiStream() override { client_->Stop(); }

    Answer prepare()
    {
        due_.reset(CreateEventW(nullptr, FALSE, FALSE, nullptr));
        woken_.reset(CreateEventW(nullptr, FALSE, FALSE, nullptr));
        if (!due_ || !woken_)
            return Answer::Failed;
        HRESULT result = client_->SetEventHandle(due_.get());
        if (SUCCEEDED(result))
            result = client_->GetBufferSize(&buffer_);
        if (SUCCEEDED(result))
            writer_ = got<IAudioRenderClient>(
                [this](IAudioRenderClient **to) { return client_->GetService(__uuidof(IAudioRenderClient), reinterpret_cast<void **>(to)); },
                &result);
        if (SUCCEEDED(result))
            clock_ = got<IAudioClock>(
                [this](IAudioClock **to) { return client_->GetService(__uuidof(IAudioClock), reinterpret_cast<void **>(to)); }, &result);
        if (SUCCEEDED(result))
            result = clock_->GetFrequency(&frequency_);
        return SUCCEEDED(result) && (buffer_ == 0 || frequency_ == 0) ? Answer::Failed : answerTo(result);
    }

    // Windows' list of volumes shows this, and not the process. It stays with the session, which every stream of a program shares.
    void tell(const Program &program)
    {
        const auto session = got<IAudioSessionControl>([this](IAudioSessionControl **to) {
            return client_->GetService(__uuidof(IAudioSessionControl), reinterpret_cast<void **>(to));
        });
        if (session) {
            SessionPlate plate(*session);
            named_ = introduce(plate, program);
        } else {
            named_ = false;
        }
    }

    bool named() const override { return named_; }
    uint32_t block() const override { return buffer_; }
    uint32_t holds() const override { return alone_ ? 2 * buffer_ : buffer_; } // alone, one block plays while the other is filled

    Answer room(uint32_t &frames) override
    {
        if (alone_) {
            frames = free_ ? buffer_ : 0;
            return Answer::Done;
        }
        UINT32 held = 0;
        const HRESULT result = client_->GetCurrentPadding(&held);
        frames = SUCCEEDED(result) ? buffer_ - std::min<uint32_t>(held, buffer_) : 0;
        return answerTo(result);
    }
    Answer write(const void *frames, uint32_t count) override
    {
        BYTE *to = nullptr;
        HRESULT result = writer_->GetBuffer(count, &to);
        if (SUCCEEDED(result)) {
            std::memcpy(to, frames, size_t(count) * frame_);
            result = writer_->ReleaseBuffer(count, 0);
        }
        free_ = false;
        return answerTo(result);
    }
    Answer start() override { return answerTo(client_->Start()); }
    void stop() override { client_->Stop(); }
    Answer wait(uint32_t ms) override
    {
        const HANDLE events[] = { woken_.get(), due_.get() };
        switch (WaitForMultipleObjects(2, events, FALSE, ms)) {
        case WAIT_OBJECT_0: return Answer::Woken;
        case WAIT_OBJECT_0 + 1: free_ = true; return Answer::Done;
        case WAIT_TIMEOUT: break;
        default: return Answer::Failed;
        }
        // A device that is gone never rings again. Only a question brings it out.
        UINT32 held = 0;
        const Answer answer = answerTo(client_->GetCurrentPadding(&held));
        return answer == Answer::Done ? Answer::Late : answer;
    }
    void wake() override { SetEvent(woken_.get()); }
    Answer heard(Heard &last) override
    {
        UINT64 place = 0, time = 0; // the time in tenths of a microsecond, on the clock of now()
        const HRESULT result = clock_->GetPosition(&place, &time);
        if (result != S_OK)
            return SUCCEEDED(result) ? Answer::Late : answerTo(result);
        last = { int64_t(place / frequency_ * rate_ + place % frequency_ * rate_ / frequency_), int64_t(time) * 100 };
        return Answer::Done;
    }

private:
    const Com<IAudioClient> client_;
    Com<IAudioRenderClient> writer_;
    Com<IAudioClock> clock_;
    Event due_, woken_;
    const bool alone_;
    const uint64_t rate_;
    const size_t frame_;
    UINT32 buffer_ = 0;
    UINT64 frequency_ = 0;
    bool free_ = true, named_ = true;
};

// Windows calls it from threads of its own.
class Watcher final : public IMMNotificationClient {
public:
    void to(Bell *bell)
    {
        std::lock_guard lock(mutex_);
        bell_ = bell;
    }
    uint32_t changes() const { return changes_.load(); }

    ULONG STDMETHODCALLTYPE AddRef() override { return ++references_; }
    ULONG STDMETHODCALLTYPE Release() override
    {
        const ULONG left = --references_;
        if (left == 0)
            delete this;
        return left;
    }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID kind, void **object) override
    {
        if (kind != __uuidof(IUnknown) && kind != __uuidof(IMMNotificationClient)) {
            *object = nullptr;
            return E_NOINTERFACE;
        }
        AddRef();
        *object = static_cast<IMMNotificationClient *>(this);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnDeviceStateChanged(LPCWSTR, DWORD) override { return shake(); }
    HRESULT STDMETHODCALLTYPE OnDeviceAdded(LPCWSTR) override { return shake(); }
    HRESULT STDMETHODCALLTYPE OnDeviceRemoved(LPCWSTR) override { return shake(); }
    HRESULT STDMETHODCALLTYPE OnDefaultDeviceChanged(EDataFlow flow, ERole role, LPCWSTR) override
    {
        return flow == eRender && role == eMultimedia ? shake() : S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnPropertyValueChanged(LPCWSTR, const PROPERTYKEY key) override
    {
        return same(key, kDeviceFormat) || same(key, kName) || same(key, kShape) || same(key, kRaw) ? shake() : S_OK;
    }

private:
    ~Watcher() = default;

    HRESULT shake()
    {
        changes_.fetch_add(1);
        std::lock_guard lock(mutex_);
        if (bell_)
            bell_->ring();
        return S_OK;
    }

    std::atomic<ULONG> references_ { 1 };
    std::atomic<uint32_t> changes_ { 1 };
    std::mutex mutex_;
    Bell *bell_ = nullptr;
};

class WasapiDevices final : public Devices {
public:
    explicit WasapiDevices(const Program &program) : program_(program), watcher_(new Watcher)
    {
        // The core's threads belong to no apartment of their own; this keeps the common one they are all in.
        if (FAILED(CoIncrementMTAUsage(&apartment_)))
            apartment_ = nullptr;
    }
    ~WasapiDevices() override
    {
        watch(nullptr);
        if (apartment_)
            CoDecrementMTAUsage(apartment_);
    }

    bool needsConsent() const override { return true; }

    Answer list(std::vector<Endpoint> &all) override
    {
        all.clear();
        HRESULT result = S_OK;
        const auto found = got<IMMDeviceCollection>(
            [this](IMMDeviceCollection **to) {
                return ready() ? system_->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, to) : E_FAIL;
            },
            &result);
        UINT count = 0;
        if (found)
            result = found->GetCount(&count);
        for (UINT i = 0; i < count; ++i)
            if (const auto device = got<IMMDevice>([&](IMMDevice **to) { return found->Item(i, to); }))
                all.push_back({ idOf(device.get()), nameOf(device.get()) });
        return all.empty() && !serves() ? Answer::Off : answerTo(result);
    }

    std::string standard() override
    {
        const auto device = got<IMMDevice>([this](IMMDevice **to) {
            return ready() ? system_->GetDefaultAudioEndpoint(eRender, eMultimedia, to) : E_FAIL;
        });
        return device ? idOf(device.get()) : std::string();
    }

    bool present(const std::string &device) override { return find(device) != nullptr; }

    // System.Devices.AudioDevice.RawProcessingSupported, which Windows wants to be true before a stream is asked for raw.
    Answer bypasses(const std::string &device) override
    {
        const auto found = find(device);
        const Property raw(found.get(), kRaw);
        return raw.value.vt == VT_BOOL && raw.value.boolVal != VARIANT_FALSE ? Answer::Done : Answer::Unfit;
    }

    Answer mix(const std::string &device, bool raw, Format &format) override
    {
        const auto found = find(device);
        if (!found)
            return Answer::Gone;
        HRESULT result = S_OK;
        const auto client = introduced(found.get(), raw, result);
        if (!client)
            return answerTo(result);
        const auto wave = mixOf(client.get(), result);
        if (!wave)
            return answerTo(result);
        uint32_t layout = 0;
        if (wave->wFormatTag == WAVE_FORMAT_EXTENSIBLE)
            layout = reinterpret_cast<const WAVEFORMATEXTENSIBLE &>(*wave).dwChannelMask;
        if (uint32_t(std::popcount(layout)) != wave->nChannels)
            layout = usualLayout(wave->nChannels);
        format = { wave->nSamplesPerSec, wave->nChannels, layout, SampleType::F32, 32, false };
        return format.usable() ? Answer::Done : Answer::Unfit;
    }

    bool worn(const std::string &device) override
    {
        const auto found = find(device);
        const Property shape(found.get(), kShape);
        return shape.value.vt == VT_UI4 && (shape.value.ulVal == Headphones || shape.value.ulVal == Headset);
    }

    Answer takes(const Setup &setup) override
    {
        const auto found = find(setup.device);
        if (!found)
            return Answer::Gone;
        HRESULT result = S_OK;
        const auto client = introduced(found.get(), setup.raw, result);
        if (!client)
            return answerTo(result);
        WAVEFORMATEXTENSIBLE wave = described(setup);
        do {
            result = client->IsFormatSupported(AUDCLNT_SHAREMODE_EXCLUSIVE, &wave.Format, nullptr);
        } while (result != S_OK && shorten(wave));
        const Answer answer = answerTo(result);
        // Drivers say no in many ways. Only these mean that no other format would do either.
        const bool ends = answer == Answer::Busy || answer == Answer::Barred || answer == Answer::Changed || answer == Answer::Off;
        return result == S_OK || ends ? answer : Answer::Unfit;
    }

    Answer open(const Setup &setup, std::unique_ptr<Stream> &stream) override
    {
        const auto found = find(setup.device);
        if (!found)
            return Answer::Gone;
        HRESULT result = S_OK;
        Com<IAudioClient> client = setup.alone ? alone(found.get(), setup, result) : shared(found.get(), setup, result);
        if (!client)
            return answerTo(result);
        auto made = std::make_unique<WasapiStream>(std::move(client), setup);
        const Answer answer = made->prepare();
        if (answer == Answer::Done) {
            made->tell(program_);
            stream = std::move(made);
        }
        return answer;
    }

    void watch(Bell *bell) override
    {
        watcher_->to(bell);
        if (bell) {
            ready();
        } else if (system_) {
            system_->UnregisterEndpointNotificationCallback(watcher_.get());
            system_.reset();
        }
    }
    uint32_t changes() const override { return watcher_->changes(); }
    int64_t now() const override
    {
        // The performance counter, as the time IAudioClock gives and as Python's perf_counter.
        return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
    }
    void enter() override
    {
        DWORD index = 0;
        task_ = AvSetMmThreadCharacteristicsW(L"Pro Audio", &index);
    }
    void leave() override
    {
        if (task_)
            AvRevertMmThreadCharacteristics(task_);
        task_ = nullptr;
    }

private:
    bool ready()
    {
        if (system_)
            return true;
        system_ = got<IMMDeviceEnumerator>([](IMMDeviceEnumerator **to) {
            return CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator),
                                    reinterpret_cast<void **>(to));
        });
        if (system_)
            system_->RegisterEndpointNotificationCallback(watcher_.get());
        return system_ != nullptr;
    }

    // The device, if it can be played on now.
    Com<IMMDevice> find(const std::string &device)
    {
        auto found = got<IMMDevice>([&](IMMDevice **to) { return ready() ? system_->GetDevice(wide(device).c_str(), to) : E_FAIL; });
        DWORD state = 0;
        return found && SUCCEEDED(found->GetState(&state)) && state == DEVICE_STATE_ACTIVE ? std::move(found) : nullptr;
    }

    static std::string idOf(IMMDevice *device)
    {
        LPWSTR text = nullptr;
        if (FAILED(device->GetId(&text)))
            return {};
        const Task<wchar_t> owned(text);
        return narrow(text);
    }

    // What Windows has written down about a device. Reading it does not touch the device.
    struct Property {
        Property(IMMDevice *device, const PROPERTYKEY &key)
        {
            PropVariantInit(&value);
            const auto store = got<IPropertyStore>(
                [device](IPropertyStore **to) { return device ? device->OpenPropertyStore(STGM_READ, to) : E_FAIL; });
            if (store)
                store->GetValue(key, &value);
        }
        ~Property() { PropVariantClear(&value); }
        Property(const Property &) = delete;
        Property &operator=(const Property &) = delete;

        PROPVARIANT value;
    };

    static std::string nameOf(IMMDevice *device)
    {
        const Property name(device, kName);
        return name.value.vt == VT_LPWSTR ? narrow(name.value.pwszVal) : std::string();
    }

    static Task<WAVEFORMATEX> mixOf(IAudioClient *client, HRESULT &result)
    {
        WAVEFORMATEX *wave = nullptr;
        result = client->GetMixFormat(&wave);
        return Task<WAVEFORMATEX>(SUCCEEDED(result) ? wave : nullptr);
    }

    // A client that has told Windows what its sound is: music, so that a call can lower it, and whether it goes past Windows'
    // effects. Told first, because what Windows then says of its mix holds for such sound. None: it cannot go past them. That
    // Windows does not hear about the music is no harm.
    Com<IAudioClient> introduced(IMMDevice *device, bool raw, HRESULT &result) const
    {
        auto client = got<IAudioClient>(
            [device](IAudioClient **to) {
                return device->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, reinterpret_cast<void **>(to));
            },
            &result);
        if (!client)
            return nullptr;
        HRESULT heard = S_OK;
        const auto newer = got<IAudioClient2>(
            [&client](IAudioClient2 **to) { return client->QueryInterface(__uuidof(IAudioClient2), reinterpret_cast<void **>(to)); },
            &heard);
        AudioClientProperties properties {};
        properties.cbSize = sizeof properties;
        properties.eCategory = program_.music ? AudioCategory_Media : AudioCategory_Other;
        properties.Options = raw ? AUDCLNT_STREAMOPTIONS_RAW : AUDCLNT_STREAMOPTIONS_NONE;
        if (newer)
            heard = newer->SetClientProperties(&properties);
        if (raw && FAILED(heard)) {
            result = heard;
            return nullptr;
        }
        return client;
    }

    Com<IAudioClient> shared(IMMDevice *device, const Setup &setup, HRESULT &result) const
    {
        auto client = introduced(device, setup.raw, result);
        const auto mix = client ? mixOf(client.get(), result) : nullptr;
        if (!mix)
            return nullptr;
        if (mix->nSamplesPerSec != setup.format.rate || mix->nChannels != setup.format.channels) {
            result = AUDCLNT_E_UNSUPPORTED_FORMAT; // it has changed since it was asked
            return nullptr;
        }
        const WAVEFORMATEXTENSIBLE ours = described(setup);
        result = client->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_EVENTCALLBACK, kShared, 0,
                                    isFloat(*mix) ? mix.get() : &ours.Format, nullptr);
        return SUCCEEDED(result) ? std::move(client) : nullptr;
    }

    Com<IAudioClient> alone(IMMDevice *device, const Setup &setup, HRESULT &result) const
    {
        WAVEFORMATEXTENSIBLE wave = described(setup);
        do {
            for (REFERENCE_TIME block : { kAlone, REFERENCE_TIME(0) }) {
                auto client = introduced(device, setup.raw, result);
                REFERENCE_TIME usual = 0, least = 0;
                if (!client || FAILED(result = client->GetDevicePeriod(&usual, &least)))
                    return nullptr;
                block = std::max(block, usual);
                result = client->Initialize(AUDCLNT_SHAREMODE_EXCLUSIVE, AUDCLNT_STREAMFLAGS_EVENTCALLBACK, block, block,
                                            &wave.Format, nullptr);
                UINT32 frames = 0;
                if (result == AUDCLNT_E_BUFFER_SIZE_NOT_ALIGNED && SUCCEEDED(client->GetBufferSize(&frames))) {
                    // The device's memory wants blocks of its own size. It has said which one fits, and wants a new client.
                    block = REFERENCE_TIME(10000000.0 * frames / setup.format.rate + 0.5);
                    client.reset();
                    client = introduced(device, setup.raw, result);
                    if (!client)
                        return nullptr;
                    result = client->Initialize(AUDCLNT_SHAREMODE_EXCLUSIVE, AUDCLNT_STREAMFLAGS_EVENTCALLBACK, block, block,
                                                &wave.Format, nullptr);
                }
                if (SUCCEEDED(result))
                    return client;
                if (result != AUDCLNT_E_INVALID_DEVICE_PERIOD && result != AUDCLNT_E_BUFFER_SIZE_ERROR)
                    break; // another block would not help
            }
        } while (result == AUDCLNT_E_UNSUPPORTED_FORMAT && shorten(wave));
        return nullptr;
    }

    const Program program_;
    CO_MTA_USAGE_COOKIE apartment_ = nullptr;
    const Com<Watcher> watcher_;
    Com<IMMDeviceEnumerator> system_;
    HANDLE task_ = nullptr; // the render thread's
};

} // namespace

std::unique_ptr<Devices> systemDevices(const Program &program) { return std::make_unique<WasapiDevices>(program); }

} // namespace srpss_audio
