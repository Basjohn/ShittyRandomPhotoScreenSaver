#pragma once

#include <string>

// What keeps the program that asks Windows for its sound devices (main.cpp) off everybody's own computer. The program itself
// asks, whoever starts it; empty: it may go on.
namespace test {

// The computer the program finds itself on.
struct Computer {
    std::string actions;     // GITHUB_ACTIONS
    std::string environment; // RUNNER_ENVIRONMENT
    std::string model;       // what its maker calls it
};

inline std::string refusedComputer(const Computer &computer)
{
    if (computer.actions != "true")
        return "no GitHub workflow has started this";
    if (computer.environment != "github-hosted")
        return "this is not one of GitHub's own machines";
    if (computer.model != "Virtual Machine")
        return "this is a real computer: " + computer.model;
    return {};
}

} // namespace test
