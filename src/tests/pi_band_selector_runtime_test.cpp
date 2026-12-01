// SPDX-License-Identifier: MIT
#include "pi_band_selector_runtime.hpp"
#include <cassert>
#include <future>

using namespace wsprrypi::pi_selector;
using namespace std::chrono_literals;

namespace {
const std::array frequencies{14097100.0, 14097101.0};
Profile profile(bool hold = false) {
    auto config = draft();
    const Json ptt = {{"enabled",true},{"pin",17},{"active_high",false}};
    config.update(Json{{"route","i2c"},{"mode","binary"},{"adapter",{{"bus",1}}},{"address",32},
                       {"idle",0},{"release_ms",0},{"settle_ms",0},{"lead_ms",0},{"tail_ms",0},
                       {"inversion_mask",255},{"between_jobs",hold ? "hold" : "idle"}});
    config["speed"] = {{"source","declared"},{"hz",100000},{"adapter",config["adapter"]}};
    config["binary"]["20m"] = 5;
    config["confirmation"] = confirmation_for(config,ptt);
    return decode(config,ptt);
}
template<class F> bool refuses(F operation) {
    try { operation(); } catch(const std::exception &) { return true; }
    return false;
}
void normal(bool hold) {
    std::vector<int> events;
    auto p = profile(hold);
    p.intermediate = 2;
    Runtime runtime(p,{
        [&](auto byte,auto,const auto &) { events.push_back(byte); return true; },
        [&](bool on) { events.push_back(on ? -1 : -2); return true; }, true});
    runtime.initialize();
    for (unsigned count = 0; count < 2; ++count) {
        const auto id = runtime.reserve(Clock::now()+1s);
        runtime.stage(id,frequencies);
        runtime.prepare(id,{});
        assert(runtime.admit(id));
        assert(runtime.finish(id,true,true));
        assert(!runtime.admit(id));
    }
    const auto skip = runtime.reserve(Clock::now()+1s);
    runtime.stage(skip,{});
    runtime.prepare(skip,{});
    assert(runtime.finish(skip,true,true));
    runtime.shutdown(true);
    std::vector<int> expected{-2,255};
    for (unsigned count=0; count<2; ++count) {
        expected.insert(expected.end(),{-2,253,250,-1,-2});
        if (!hold) expected.push_back(255);
    }
    expected.insert(expected.end(),{-2,255});
    assert(events == expected);
}
void late_write() {
    std::promise<void> release;
    auto blocked = release.get_future();
    std::vector<int> writes;
    Runtime runtime(profile(),{
        [&](auto byte,auto,const auto &invalid) {
            writes.push_back(byte);
            if (byte==250) { blocked.wait(); assert(invalid.load()); }
            return true;
        }, [](bool asserted) { assert(!asserted); return true; }, true});
    runtime.initialize();
    const auto id = runtime.reserve(Clock::now()+1s);
    runtime.stage(id,frequencies);
    assert(refuses([&]{ runtime.prepare(id,{}); }));
    assert(!runtime.admit(id));
    assert(!runtime.status().at("commanded_state_known").get<bool>());
    assert(refuses([&]{ runtime.reserve(Clock::now()+1s); }));
    auto clean = std::async(std::launch::async,[&]{return runtime.finish(id,false,true);});
    assert(clean.wait_for(20ms)==std::future_status::timeout);
    release.set_value();
    assert(!clean.get());
    assert((writes==std::vector<int>{255,250,255}));
    assert(refuses([&]{ runtime.reserve(Clock::now()+1s); }));
}
void cancel_during_hold(int phase) {
    auto p = profile();
    p.release_ms = phase==0 ? 120 : 0;
    p.intermediate = 2;
    p.dwell_ms = phase==1 ? 120 : 0;
    p.settle_ms = phase==2 ? 120 : 0;
    p.lead_ms = phase==3 ? 120 : 0;
    bool armed = false;
    std::promise<void> entered;
    std::vector<int> events;
    auto observe=[&](int value){
        events.push_back(value);
        if (armed && value==std::array{-2,253,250,-1}[phase]) {
            armed=false;
            entered.set_value();
        }
    };
    Runtime runtime(p,{[&](auto byte,auto,const auto &){observe(byte);return true;},
                       [&](bool on){observe(on?-1:-2);return true;},true});
    runtime.initialize();
    armed=true;
    const auto id=runtime.reserve(Clock::now()+1s);
    runtime.stage(id,frequencies);
    auto prepare=std::async(std::launch::async,[&]{return refuses([&]{runtime.prepare(id,{});});});
    assert(entered.get_future().wait_for(2s)==std::future_status::ready);
    runtime.cancel(id);
    assert(prepare.get() && !runtime.admit(id));
    (void)runtime.finish(id,false,true);
    assert(events.back()==255);
    assert(std::count(events.begin(),events.end(),-1)==(phase==3?1:0));
}

void blocked_startup() {
    std::promise<void> release;
    auto gate=release.get_future();
    std::atomic<unsigned> writes{};
    Runtime runtime(profile(),{[&](auto byte,auto,const auto &invalid){
        assert(byte==255);
        if (++writes==1) {gate.wait();assert(invalid.load());}
        return true;
    },[](bool on){assert(!on);return true;},true});
    assert(refuses([&]{runtime.initialize();}));
    assert(runtime.owned() && !runtime.status()["commanded_state_known"].get<bool>());
    release.set_value();
    runtime.shutdown(true);
    assert(writes==2 && !runtime.owned() && !runtime.status()["fault"].get<std::string>().empty());
}

void maximum_cleanup() {
    auto p=profile();
    p.tail_ms=1000;p.release_ms=1000;
    std::vector<int> events;
    Runtime runtime(p,{[&](auto byte,auto,const auto &){events.push_back(byte);return true;},
                       [&](bool on){events.push_back(on?-1:-2);return true;},false});
    runtime.initialize();
    const auto id=runtime.reserve(Clock::now()+1s);
    runtime.stage(id,frequencies);
    assert(refuses([&]{runtime.prepare(id,Clock::now()+500ms);}));
    runtime.prepare(id,{});
    const auto start=Clock::now();
    assert(runtime.admit(id) && runtime.finish(id,true,true));
    assert(Clock::now()-start>=2s && runtime.status()["ptt_configured"]==false);
    assert((events==std::vector<int>{-2,255,-2,250,-1,-2,255}));
}

void stop_during_tail() {
    auto p = profile(true);
    p.tail_ms = 1000;
    std::vector<int> events;
    Runtime runtime(p,{[&](auto byte,auto,const auto &) { events.push_back(byte);return true; },
                       [&](bool on) { events.push_back(on?-1:-2);return true; },true});
    runtime.initialize();
    const auto id = runtime.reserve(Clock::now()+1s);
    runtime.stage(id,frequencies);
    runtime.prepare(id,{});
    auto tail = std::async(std::launch::async,[&]{return runtime.finish(id,true,true);});
    const auto deadline=Clock::now()+500ms;
    while(!runtime.status().at("cleanup_pending").get<bool>() && Clock::now()<deadline)
        std::this_thread::yield();
    assert(runtime.owned());
    runtime.cancel(id);
    assert(tail.wait_for(500ms)==std::future_status::ready && tail.get());
    assert((events == std::vector<int>{-2,255,-2,250,-1,-2,255}));
}
}
int main() {
    normal(false);
    normal(true);
    late_write();
    stop_during_tail();
    for (int phase=0;phase<4;++phase) cancel_during_hold(phase);
    maximum_cleanup();
    blocked_startup();
    Runtime lost(profile(),{[](auto,auto,const auto &) { return true; },
            [](bool){ return true; },true,[]{throw std::runtime_error("Rebound");}});
    lost.initialize();
    const auto id=lost.reserve(Clock::now()+1s);
    lost.stage(id,frequencies);
    lost.prepare(id,{});
    assert(!lost.admit(id));
    assert(!lost.status()["commanded_state_known"].get<bool>());
    assert(!lost.finish(id,false,true));
}
