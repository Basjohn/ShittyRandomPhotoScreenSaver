// The two questions that keep the null-sink program silent for everybody (guard.h). Nothing is started or asked here.
#include "../harness.h"
#include "guard.h"

using namespace test;

TEST(the_null_sink_program_runs_on_githubs_own_machines_and_nowhere_else)
{
    const Place runner { "true", "github-hosted", "6.8.0-1021-azure", "", false };
    CHECK(refusedPlace(runner).empty());
    CHECK(!refusedPlace({}).empty());
    const auto refused = [&runner](auto change) {
        Place place = runner;
        change(place);
        return !refusedPlace(place).empty();
    };
    CHECK(refused([](Place &place) { place.actions.clear(); }));
    CHECK(refused([](Place &place) { place.environment = "self-hosted"; }));
    CHECK(refused([](Place &place) { place.kernel = "5.15.167.4-microsoft-standard-WSL2"; }));
    CHECK(refused([](Place &place) { place.kernel = "4.4.0-19041-Microsoft"; }));
    CHECK(refused([](Place &place) { place.distribution = "Ubuntu-22.04"; }));
    CHECK(refused([](Place &place) { place.wslg = true; }));
}

TEST(the_null_sink_program_plays_on_the_null_sink_alone_or_not_at_all)
{
    CHECK(refusedSinks({ { kNullSink, "Null Output" } }).empty());
    CHECK(!refusedSinks({}).empty());
    CHECK(!refusedSinks({ { "alsa_output.pci.analog-stereo", "Loudspeakers" } }).empty());
    CHECK(!refusedSinks({ { kNullSink, "Null Output" }, { "RDPSink", "RDP Sink" } }).empty());
}
