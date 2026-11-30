// SPDX-License-Identifier: MIT
// Run only in the disposable Linux History pair fixture.
#include "history_observation_transport.hpp"
#include "history_udp/receipts.hpp"
#include "history_udp/server.hpp"
#include <arpa/inet.h>
#include <cassert>
#include <fstream>
#include <iostream>
#include <net/if.h>
#include <sys/stat.h>

int main(int argc, char** argv) {
    using namespace wsprrypi::history_udp;
    if (argc != 7) return 2;
    const std::string pi = argv[2];
    const auto clock = [] {
        std::int64_t elapsed = 0;
        std::ifstream input("/sync/retention-clock");
        if (input)
            assert(input >> elapsed);
        return Receipts::ClockSample{"pair",1'700'000'000+elapsed,elapsed,true};
    };
    const Receipts::Retention retention{clock,true,30720};
    if (std::string_view(argv[1]) == "initialize") {
        const std::string directory = "/var/lib/wsprrypi-history";
        assert(mkdir(directory.c_str(), 0700) == 0);
        const std::string incarnation(32, 'e');
        Receipts receipts(directory, pi, incarnation, Receipts::Open::Initialize,retention);
        Route route{if_nametoindex("eth0"), {}, {}, 15514};
        assert(route.ifindex && inet_pton(AF_INET, argv[3], route.source.data()) == 1 &&
               inet_pton(AF_INET, argv[4], route.destination.data()) == 1);
        Key key;
        key.fill(0x55);
        Candidate candidate{std::string(32,'1'), pi, std::string(32,'3'), std::string(32,'4'),
                            1, key, route, "fixture", "Test"};
        assert(receipts.prepare(candidate) && receipts.activate(candidate, std::string(32,'a'), 1));
        std::ofstream(directory + "/incarnation") << incarnation;
        assert(chmod((directory + "/incarnation").c_str(), 0600) == 0);
    } else if (std::string_view(argv[1]) != "reopen") return 2;
    Server ingress(pi,retention);
    std::shared_ptr<Receipts> receipts;
    ingress.when_initialized([&](auto owner){ receipts = owner; });
    assert(receipts && receipts->maintain());
    wsprrypi::history::Store native(pi,receipts);
    wsprrypi::history::ObservationServer socket(native, {argv[5], argv[6]},
        [&](auto position) { return ingress.observe(position); });
    std::cout << "ready" << std::endl;
    std::cin.get();
}
