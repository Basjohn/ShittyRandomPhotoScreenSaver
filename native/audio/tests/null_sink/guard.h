#pragma once

#include <string>
#include <vector>

#include "../../src/engine/output.h"

// What keeps the null-sink program (main.cpp) from ever making a sound for anybody. Both questions are asked by the program
// itself, whoever starts it; empty: it may go on.
namespace test {

inline constexpr const char *kNullSink = "srpss_null";

// The machine the program finds itself on.
struct Place {
    std::string actions;      // GITHUB_ACTIONS
    std::string environment;  // RUNNER_ENVIRONMENT
    std::string kernel;       // the system's own name for its release
    std::string distribution; // WSL_DISTRO_NAME
    bool wslg = false;        // Windows' sound and pictures for its Linux are there
};

inline std::string refusedPlace(const Place &place)
{
    if (place.actions != "true")
        return "no GitHub workflow has started this";
    if (place.environment != "github-hosted")
        return "this is not one of GitHub's own machines";
    if (place.kernel.find("icrosoft") != std::string::npos)
        return "this is a Linux inside Windows, whose sound comes out of Windows' loudspeakers";
    if (!place.distribution.empty())
        return "a Linux inside Windows has started this";
    if (place.wslg)
        return "Windows' loudspeakers are within reach";
    return {};
}

// What the server has to play on.
inline std::string refusedSinks(const std::vector<srpss_audio::Endpoint> &sinks)
{
    if (sinks.empty())
        return "the server has no sink";
    if (sinks.size() > 1)
        return "the server has more than the null sink";
    if (sinks.front().id != kNullSink)
        return "the server's sink is another one: " + sinks.front().id;
    return {};
}

} // namespace test
