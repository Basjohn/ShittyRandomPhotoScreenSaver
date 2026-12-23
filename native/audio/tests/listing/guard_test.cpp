// The question that keeps the listing program off everybody's own computer (guard.h). Nothing is started or asked here.
#include "../harness.h"
#include "guard.h"

using namespace test;

TEST(the_listing_program_runs_on_githubs_own_windows_machines_and_nowhere_else)
{
    const Computer runner { "true", "github-hosted", "Virtual Machine" };
    CHECK(refusedComputer(runner).empty());
    CHECK(!refusedComputer({}).empty());
    const auto refused = [&runner](auto change) {
        Computer computer = runner;
        change(computer);
        return !refusedComputer(computer).empty();
    };
    CHECK(refused([](Computer &computer) { computer.actions.clear(); }));
    CHECK(refused([](Computer &computer) { computer.environment = "self-hosted"; }));
    CHECK(refused([](Computer &computer) { computer.model = "MS-7D75"; }));
    CHECK(refused([](Computer &computer) { computer.model.clear(); })); // nobody could say
}
