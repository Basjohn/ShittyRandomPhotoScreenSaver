// srpss_audio_listing --scratch DIR [--json FILE]
// What the module says about Windows' sound devices, on GitHub's own Windows machines and nowhere else: it refuses every
// other place before it does anything (guard.h). It reads what Windows has written down about its devices and opens none:
// it has no agreement to any run, without which nothing is opened, and never asks for a stream. The machine has no device,
// and its sound service is stopped and started, so what is proven is the answer of a computer without sound.
// Not part of srpss_audio_tests or of the module. Only the workflow builds it, with SRPSS_AUDIO_LISTING.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <mmdeviceapi.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>

#include "../../src/device/device_output.h"
#include "../../src/engine/bell.h"
#include "../harness.h"
#include "guard.h"

using namespace srpss_audio;
using namespace test;

namespace {

[[noreturn]] void refuse(const std::string &why)
{
    std::fprintf(stderr, "The listing program does not run: %s.\n", why.c_str());
    std::fflush(stderr);
    std::_Exit(3);
}

std::string variable(const char *name)
{
    char value[256] = {};
    const DWORD length = GetEnvironmentVariableA(name, value, sizeof value);
    return length < sizeof value ? std::string(value, length) : std::string();
}

Computer here()
{
    char model[256] = {};
    DWORD size = sizeof model;
    const LSTATUS found = RegGetValueA(HKEY_LOCAL_MACHINE, "HARDWARE\\DESCRIPTION\\System\\BIOS", "SystemProductName", RRF_RT_REG_SZ,
                                       nullptr, model, &size);
    return { variable("GITHUB_ACTIONS"), variable("RUNNER_ENVIRONMENT"), found == ERROR_SUCCESS ? model : "" };
}

// Audiosrv is Windows' sound service, AudioEndpointBuilder the one below it that knows the devices.
bool runs(const wchar_t *service)
{
    const SC_HANDLE all = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT);
    const SC_HANDLE one = all ? OpenServiceW(all, service, SERVICE_QUERY_STATUS) : nullptr;
    SERVICE_STATUS status {};
    const bool known = one && QueryServiceStatus(one, &status);
    if (one)
        CloseServiceHandle(one);
    if (all)
        CloseServiceHandle(all);
    CHECK(known);
    return status.dwCurrentState == SERVICE_RUNNING;
}

// Windows' own number for its answer: what the module makes a sentence of.
std::string number()
{
    IMMDeviceEnumerator *system = nullptr;
    IMMDeviceCollection *devices = nullptr;
    HRESULT result = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator),
                                      reinterpret_cast<void **>(&system));
    if (SUCCEEDED(result))
        result = system->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &devices);
    if (devices)
        devices->Release();
    if (system)
        system->Release();
    char text[16];
    std::snprintf(text, sizeof text, "0x%08lX", static_cast<unsigned long>(result));
    return text;
}

// What a player would show. No agreement goes with it, so whatever were wrong above, no device could be opened.
OutputState told()
{
    DeviceOutput output(systemDevices({}));
    Bell bell;
    output.listen(&bell);
    output.look();
    const OutputState state = output.state();
    output.listen(nullptr);
    return state;
}

OutputState toldWhile(const char *what)
{
    const OutputState state = told();
    const bool sound = runs(L"Audiosrv"), below = runs(L"AudioEndpointBuilder");
    note(std::string(what) + ": Audiosrv " + (sound ? "runs" : "stands") + ", AudioEndpointBuilder " + (below ? "runs" : "stands")
         + ", Windows says " + number() + ", " + std::to_string(state.devices.size()) + " devices, \"" + state.trouble.text + "\"");
    return state;
}

// Nothing to play on, and said so.
void checkNone(const OutputState &state)
{
    CHECK(state.devices.empty() && !state.ready && state.device.empty() && state.name.empty());
    CHECK(state.trouble.fault == Fault::Device && !state.trouble.text.empty());
}

} // namespace

TEST(windows_tells_its_devices_or_why_there_is_none)
{
    const OutputState state = toldWhile("as it is");
    if (state.devices.empty())
        return checkNone(state);
    // These machines have none. Should one ever have some, their names are there and one of them is the system's own.
    CHECK(state.ready && !state.name.empty() && !state.trouble.failed());
    for (const Endpoint &one : state.devices)
        CHECK(!one.id.empty() && !one.name.empty());
    CHECK(std::any_of(state.devices.begin(), state.devices.end(), [&](const Endpoint &one) { return one.id == state.device; }));
}

TEST(a_stopped_sound_service_is_an_answer_and_no_failure)
{
    // Windows itself calls it a success and names no device. The user is told that the service is what is missing.
    const std::string usual = told().trouble.text;
    std::system("net stop Audiosrv /y >NUL 2>&1");
    CHECK(!runs(L"Audiosrv"));
    const OutputState without = toldWhile("without the sound service");
    checkNone(without);
    CHECK(without.trouble.text != usual);
    std::system("net stop AudioEndpointBuilder /y >NUL 2>&1");
    CHECK(!runs(L"AudioEndpointBuilder"));
    const OutputState both = toldWhile("without the one below it");
    checkNone(both);
    CHECK_SAME(both.trouble.text, without.trouble.text);
    std::system("net start Audiosrv >NUL 2>&1"); // and with it what it needs
    CHECK(runs(L"Audiosrv") && runs(L"AudioEndpointBuilder"));
    CHECK_SAME(toldWhile("both again").trouble.text, usual);
}

int main(int argc, char **argv)
{
    if (const std::string why = refusedComputer(here()); !why.empty())
        refuse(why);
    CO_MTA_USAGE_COOKIE apartment = nullptr;
    CoIncrementMTAUsage(&apartment); // for number(); the module's own part sees to itself
    return test::program(argc, argv);
}
