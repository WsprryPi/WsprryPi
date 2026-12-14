// SPDX-License-Identifier: MIT
// Build this fixture against the selected candidate or the last trial owner.
#include "history_fixture_signing.hpp"
#include "history_udp/receipts.hpp"

#include <cassert>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <unistd.h>

using namespace wsprrypi::history_udp;

int main(int argc,char** argv) {
    assert(argc >= 3);
    const std::string operation = argv[1], directory = argv[2];
    std::ifstream input("../docs/development/history-observation/pico-udp/fixtures.json");
    const auto fixtures = Json::parse(input);
    const auto seed = fixtures.at("cases")[0].at("datagram").get<std::string>();
    auto packet = Json::parse(seed);
    const auto original = decode(seed);
    assert(original);
    Key key{};
    key.fill(0x55);
    const std::string incarnation(32,'f');
    Route route{1,{192,0,2,1},{192,0,2,2},15514};
    Candidate grant{original->pico,original->pi,original->assignment,std::string(32,'e'),1,key,route,"field","Fixture"};
    try {
        const auto mode = (operation == "trial" || operation == "trial-saturated") ? Receipts::Open::Initialize : Receipts::Open::Existing;
#ifndef HISTORY_TRIAL_OWNER
        if (operation == "production-next") {
            Receipts production(directory,grant.pi,incarnation,Receipts::Open::Existing);
            packet[8] = "2049";
            packet[9][1] = "0000000000000801";
            const auto bytes = fixture::signed_data(packet,key);
            assert(production.receive(bytes,route) == acknowledgment(*decode(bytes),key));
            std::cout << production.observation(std::nullopt) << std::endl;
            return 0;
        }
        std::int64_t seconds = argc > 3 ? std::stoll(argv[3]) : 0;
        Receipts::Retention retention{[&] { return Receipts::ClockSample{"fixture",1700000000+seconds,seconds,true}; },30720};
        if (operation == "clock") {
            assert(argc == 7);
            retention.clock = [&] {
                return Receipts::ClockSample{argv[4],std::stoll(argv[5]),seconds,std::string_view(argv[6])=="trusted"};
            };
        }
        if (operation.starts_with("cut-")) {
            retention.observe_commit = [&](Receipts::Write write, Receipts::Phase phase) {
                const std::string name = write == Receipts::Write::Migration ? "migration" :
                    write == Receipts::Write::Expiry ? "expiry" : write == Receipts::Write::AckFence ? "fence" :
                    write == Receipts::Write::CleanStop ? "clean" :
                    write == Receipts::Write::Retirement ? "retire" : "publication";
                if (operation == "cut-" + name + (phase == Receipts::Phase::BeforeCommit ? "-before" : "-after"))
                    _exit(73);
            };
        }
        Receipts store(directory,grant.pi,incarnation,mode,retention);
#else
        Receipts store(directory,grant.pi,incarnation,mode);
#endif
        if (operation == "trial-saturated") {
            assert(argc == 4);
            assert(store.prepare(grant) && store.activate(grant,original->boot,original->generation));
            for (unsigned n=1; n<=127; ++n) {
                char occurrence[17];
                std::snprintf(occurrence,sizeof(occurrence),"%016x",n);
                packet[8]=std::to_string(n);
                packet[9][1]=occurrence;
                assert(store.receive(fixture::signed_data(packet,key),route));
                auto conflict=packet;
                conflict[9][4]="0000001ae9d1f201";
                assert(!store.receive(fixture::signed_data(conflict,key),route));
            }
            assert(store.retire(grant.pico,grant.assignment,1));
            grant.assignment=std::string(32,argv[3][0]);
            assert(store.prepare(grant) && store.retire(grant.pico,grant.assignment,1));
            grant.assignment=std::string(32,'d');
            assert(store.prepare(grant));
        }
        if (operation == "trial") {
            const int count = std::stoi(argv[3]);
            if (count) {
                assert(store.prepare(grant) && store.activate(grant,original->boot,original->generation));
                for (int i = 1; i <= count; ++i) {
                    char occurrence[17];
                    std::snprintf(occurrence,sizeof(occurrence),"%016x",i);
                    packet[9][1] = occurrence;
                    packet[8] = std::to_string(i);
                    assert(store.receive(fixture::signed_data(packet,key),route));
                }
                if (count > 1) {
                    for (char suffix : {'b','c'}) {
                        Candidate peer = grant;
                        peer.pico = std::string(32,suffix);
                        peer.assignment = std::string(32,suffix);
                        assert(store.prepare(peer));
                        if (suffix == 'c') {
                            assert(store.activate(peer,original->boot,original->generation));
                            assert(store.retire(peer.pico,peer.assignment,1));
                        }
                    }
                }
            }
        }
#ifndef HISTORY_TRIAL_OWNER
        if (operation == "commission") {
            // The last recorded assignment belongs to the previous Pico; its
            // original activated assignment must still refuse a different Pico.
            auto newly_added = grant;
            newly_added.pico=std::string(32,'9');
            assert(!store.prepare(newly_added));
            newly_added.assignment=std::string(32,'7');
            assert(store.prepare(newly_added));
            assert(store.activate(newly_added,original->boot,original->generation));
        }
        if (operation == "retire" || operation.starts_with("cut-retire")) {
            assert(store.retire(grant.pico,grant.assignment,grant.epoch));
        } else if (operation == "pressure") {
            std::string accepted;
            unsigned n = 2;
            for (; n < 2048; ++n) {
                char value[17];
                std::snprintf(value,sizeof(value),"%016x",n);
                packet[8]=std::to_string(n);
                packet[9][1]=value;
                auto bytes=fixture::signed_data(packet,key);
                if (!store.receive(bytes,route))
                    break;
                accepted=bytes;
            }
            assert(n > 2 && n < 2048 && store.receive(accepted,route));
            assert(store.retire(grant.pico,grant.assignment,1) && !store.receive(accepted,route));
        } else if (operation == "probe-fence") {
            packet[8]="1";
            packet[9][1]="0000000000000001";
            return store.receive(fixture::signed_data(packet,key),route) ? 0 : 3;
        } else if (operation.starts_with("cut-clean") || operation.starts_with("cut-publication")) {
            const std::string process(32,'a');
            auto session = store.open_session(process);
            if (operation == "retire" || operation.starts_with("cut-retire")) {
            assert(store.retire(grant.pico,grant.assignment,grant.epoch));
        } else if (operation == "pressure") {
            std::string accepted;
            unsigned n = 2;
            for (; n < 2048; ++n) {
                char value[17];
                std::snprintf(value,sizeof(value),"%016x",n);
                packet[8]=std::to_string(n);
                packet[9][1]=value;
                auto bytes=fixture::signed_data(packet,key);
                if (!store.receive(bytes,route))
                    break;
                accepted=bytes;
            }
            assert(n > 2 && n < 2048 && store.receive(accepted,route));
            assert(store.retire(grant.pico,grant.assignment,1) && !store.receive(accepted,route));
        } else if (operation == "probe-fence") {
            packet[8]="1";
            packet[9][1]="0000000000000001";
            return store.receive(fixture::signed_data(packet,key),route) ? 0 : 3;
        } else if (operation.starts_with("cut-clean")) {
                store.close_session(process);
            } else {
                const wsprrypi::history::NativePublication observation{1,false,0,0,"{}"};
                store.publish(process,session.head,std::span(&observation,1),0,false);
            }
        } else if (operation == "clock" || operation == "expire" || operation.starts_with("cut-expiry")) {
            assert(store.maintain());
        } else if (operation == "retry" || operation.starts_with("cut-fence")) {
            packet[8] = "1";
            packet[9][1] = "0000000000000001";
            auto bytes = fixture::signed_data(packet,key);
            assert(store.receive(bytes,route) == acknowledgment(*decode(bytes),key));
        }
#endif
        const auto cursor = argc > 4 && operation != "clock" ? std::optional<std::string_view>(argv[4]) : std::nullopt;
        std::cout << store.observation(cursor) << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
