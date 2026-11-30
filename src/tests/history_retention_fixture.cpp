// SPDX-License-Identifier: MIT
#include "history_fixture_signing.hpp"
#include "history_observation_transport.hpp"
#include "history_udp/receipts.hpp"

#include <algorithm>
#include <atomic>
#include <cassert>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <thread>

using namespace wsprrypi;
using namespace history_udp;
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

namespace {
std::string hex(std::uint64_t n, int width) {
    std::ostringstream text;
    text << std::hex << std::setw(width) << std::setfill('0') << n;
    return text.str();
}

struct Samples {
    std::vector<std::int64_t> wall, cpu;
    void take(auto action) {
        const auto start = Clock::now();
        timespec before{}, after{};
        assert(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&before) == 0);
        action();
        assert(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&after) == 0);
        cpu.push_back((after.tv_sec-before.tv_sec)*1'000'000'000LL+after.tv_nsec-before.tv_nsec);
        wall.push_back(std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count());
    }
    Json report() {
        const auto stats = [](auto& samples) {
            std::sort(samples.begin(),samples.end());
            return Json{{"p99_ns",samples[(samples.size()-1)*99/100]},{"max_ns",samples.back()}};
        };
        return {{"wall",stats(wall)},{"thread_cpu",stats(cpu)}};
    }
};
}

// Requests and acknowledgments use stdin/stdout to let an independently
// credentialed reader drain each burst through the actual observation socket.
int main(int argc, char** argv) {
    assert(argc == 6);
    const fs::path database_dir = argv[1];
    const auto picos = std::stoi(argv[4]);
    assert(picos >= 1 && picos <= 8);
    const auto pages = std::stoll(argv[5]);
    std::ifstream source("../docs/development/history-observation/pico-udp/fixtures.json");
    const auto vectors = Json::parse(source);
    auto packet = Json::parse(vectors.at("cases")[0].at("datagram").get<std::string>());
    Key key{};
    key.fill(0x55);
    const std::string pi = packet[3];
    std::atomic<std::int64_t> elapsed{};
    const auto sample = [&] {
        const auto n = elapsed.load();
        return Receipts::ClockSample{"fixture-boot",1'700'000'000+n,n,true};
    };
    auto owner = std::make_shared<Receipts>(database_dir.string(),pi,std::string(32,'f'),Receipts::Open::Initialize,
                                           Receipts::Retention{sample,true,pages});
    const auto original = decode(vectors.at("cases")[0].at("datagram").get<std::string>());
    std::vector<Candidate> grants;
    for (int i = 1; i <= picos; ++i) {
        Route route{1,{192,0,2,static_cast<unsigned char>(i)},{192,0,2,200},15514};
        grants.push_back({hex(i,32),pi,hex(i+16,32),hex(i+32,32),1,key,route,"field","Fixture"});
        assert(owner->prepare(grants.back()) && owner->activate(grants.back(),original->boot,original->generation));
    }
    history::Store native(pi,owner);
    history::ObservationServer endpoint(native,{argv[2],argv[3]},[&](auto cursor) { return owner->observation(cursor); });
    std::cout << "ready" << std::endl;
    std::uint64_t slots = 0, peak = 0;
    Samples callbacks, commits;
    const auto measure = [&] {
        std::uint64_t total = 0;
        for (const auto suffix : {"","-wal","-shm"}) {
            const auto path = database_dir / (std::string("history-receipts.sqlite3")+suffix);
            if (fs::exists(path))
                total += fs::file_size(path);
        }
        peak = std::max(peak,total);
        assert(total <= 268435456);
    };
    for (unsigned count; std::cin >> count;) {
        if (!count)
            break;
        assert(count <= 32);
        for (unsigned i = 0; i < count; ++i) {
            ++slots;
            elapsed.store((slots-1)*120);
            assert(owner->maintain());
            measure();
            history::Context context;
            context.frequency_nhz.value = 3'570'100'000'000'000ULL;
            history::Generation gen{};
            callbacks.take([&] { gen = native.admit(context); });
            assert(gen);
            callbacks.take([&] { native.started(gen); });
            callbacks.take([&] { native.terminal(gen,{history::SourceOutcome::Complete,history::Cleanup::Confirmed},true); });
            for (const auto& grant : grants) {
                packet[2] = grant.pico;
                packet[4] = grant.assignment;
                packet[8] = std::to_string(slots);
                packet[9][1] = hex(slots,16);
                const auto bytes = fixture::signed_data(packet,key);
                const auto expected = acknowledgment(*decode(bytes),key);
                assert(expected);
                commits.take([&] { assert(owner->receive(bytes,grant.route) == expected); });
                measure();
            }
            const auto until = Clock::now()+std::chrono::seconds(5);
            while (native.snapshot().window.head.sequence < slots*3) {
                assert(Clock::now() < until);
                std::this_thread::yield();
            }
            measure();
        }
        std::cout << slots << std::endl;
    }
    std::cout << Json{{"slots",slots},{"picos",picos},{"peak_bytes",peak},
                      {"callbacks",callbacks.report()},{"commit_ack",commits.report()}}.dump() << std::endl;
}
