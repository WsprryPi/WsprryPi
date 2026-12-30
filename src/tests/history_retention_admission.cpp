// SPDX-License-Identifier: MIT
#include "history_fixture_signing.hpp"
#include "history_udp/receipts.hpp"

#include <algorithm>
#include <cassert>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <map>
#include <numeric>
#include <random>
#include <unistd.h>

using namespace wsprrypi::history_udp;

int main() {
    char folder[] = "/tmp/wsprry-history-admission-XXXXXX";
    assert(mkdtemp(folder));
    struct Cleanup {
        std::filesystem::path path;
        ~Cleanup() { std::filesystem::remove_all(path); }
    } cleanup{folder};
    std::ifstream input("../docs/development/history-observation/pico-udp/fixtures.json");
    const auto examples = Json::parse(input)["cases"];
    auto packet = Json::parse(examples[0]["datagram"].get<std::string>());
    const auto sample = decode(packet.dump());
    assert(sample);
    Key key{};
    key.fill(0x55);
    Route route{1,{192,0,2,1},{192,0,2,2},15514};
    Candidate current{sample->pico,sample->pi,sample->assignment,std::string(32,'e'),1,key,route,"field","Fixture"};
    std::int64_t elapsed = 0;
    // SQLite refuses symlink ancestors, including the macOS /tmp alias.
    Receipts store(std::filesystem::canonical(folder).string(),current.pi,std::string(32,'f'),Receipts::Open::Initialize,
                   Receipts::Retention{[&] { return Receipts::ClockSample{"fixture",1700000000+elapsed,elapsed,true}; },
                                       30720});
    assert(store.prepare(current) && store.activate(current,sample->boot,sample->generation));
    const auto head = [&] { return Json::parse(store.observation({})).at("head").get<std::string>(); };
    std::map<unsigned,unsigned> occurrence_to_sequence;
    std::map<unsigned,std::string> admitted;
    std::mt19937 shuffle(4731);
    for (unsigned start=1; start<512; start+=32) {
        std::array<unsigned,32> order{};
        std::iota(order.begin(),order.end(),start);
        std::shuffle(order.begin(),order.end(),shuffle);
        for (auto sequence : order) {
            if (sequence == 337)
                continue; // A deliberately missing delivery used by the later Gap.
            const auto occurrence = sequence <= 256 ? sequence : 256+(sequence*37)%1021+1;
            assert(occurrence_to_sequence.emplace(occurrence,sequence).second);
            char digits[17];
            std::snprintf(digits,sizeof(digits),"%016x",occurrence);
            packet[8]=std::to_string(sequence);
            packet[9][1]=digits;
            const auto bytes=fixture::signed_data(packet,key);
            assert(store.receive(bytes,route)==acknowledgment(*decode(bytes),key));
            admitted.emplace(sequence,bytes);
        }
    }
    elapsed=8*86400;
    const auto previous=head();
    for (unsigned i=0; i<20; ++i)
        assert(store.maintain());
    assert(Json::parse(store.observation({}))["origin"]==previous);
    for (const auto& [sequence,bytes] : admitted) {
        const auto ack=store.receive(bytes,route);
        if (sequence>=512-255)
            assert(ack==acknowledgment(*decode(bytes),key));
        else
            assert(!ack);
    }
    assert(head()==previous);

    auto gap=Json::parse(examples[2]["datagram"].get<std::string>());
    gap[9]=Json::array({"overflow","330","340"});
    const auto send_gap=[&](unsigned sequence) {
        gap[8]=std::to_string(sequence);
        return store.receive(fixture::signed_data(gap,key),route);
    };
    assert(!send_gap(2));
    auto first=send_gap(1);
    assert(first && send_gap(1)==first);
    auto projected=Json::parse(store.observation(previous));
    assert(projected["records"][0]["gap"]["missing_at_receipt"]==Json::array({Json::array({"337","337"})}));
    assert(!send_gap(3));
    assert(send_gap(2) && !send_gap(1));

    // Rebind the same Pico boot twice. The target of each invalidation must
    // continue to resolve through the original, now expired delivery scope.
    const auto initial=current;
    for (unsigned turn=0; turn<2; ++turn) {
        if (turn) {
            assert(store.retire(current.pico,current.assignment,current.epoch));
            current.assignment=std::string(32,'b');
            current.epoch=1;
        } else {
            ++current.epoch;
        }
        current.operation=std::string(32,turn?'a':'c');
        current.key.fill(turn?0x67:0x56);
        assert(store.prepare(current) && store.activate(current,sample->boot,sample->generation));
        auto state=head();
        unsigned tested=0;
        for (const auto& [occurrence,target] : occurrence_to_sequence) {
            if (target%57!=0)
                continue;
            auto contradiction=Json::parse(admitted.at(target));
            contradiction[4]=current.assignment;
            contradiction[7]=std::to_string(current.epoch);
            contradiction[8]="1";
            auto bytes=fixture::signed_data(contradiction,current.key);
            assert(!store.receive(bytes,route) && !store.receive(bytes,route));
            if (!turn) {
                const auto page=Json::parse(store.observation(state));
                const auto& records=page["records"];
                assert(records.size()==1 && records[0]["kind"]=="completion_conflict" &&
                       records[0]["sequence"]==std::to_string(target) && records[0]["assignment"]==initial.assignment);
            } else {
                assert(head()==state);
            }
            state=head();
            ++tested;
        }
        assert(tested==8);
    }
    assert(store.retire(current.pico,current.assignment,current.epoch));
    assert(!store.prepare(initial));
}
