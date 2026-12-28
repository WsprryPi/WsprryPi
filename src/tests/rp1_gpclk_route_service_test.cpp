// SPDX-License-Identifier: MIT
#include "../rp1_gpclk_route_service.hpp"
#include <cassert>
#include <iostream>
#include <system_error>

using Json = nlohmann::json;
using wsprrypi::Rp1GpclkRouteService;

template<class Action> void refuses(Action action) {
    try { action(); }
    catch (const std::exception &) { return; }
    throw std::logic_error("unexpected success");
}

int main() {
    unsigned active = 0, generation = 0;
    bool inhibited = true, saved = false;
    std::string calls, fail;
    auto command = [&](std::string op) {
        calls += op + " ";
        if (op == fail) throw std::runtime_error("busy");
        if (op != "status") {
            assert(op == "remove" ? active != 0 : active == 0);
            active = op == "remove" ? 0 : op == "gpio4" ? 1 : 2;
            ++generation;
        }
        Json j = {{"route",active},{"session",21},{"generation",generation},
                  {"flags",active ? 6 : 0},{"overlay",active ? 8 : 0},{"error",0}};
        if (op != "remove") {
            j["pair"]="v1-"+std::string(64,'a');
            j["outputInhibited"]=inhibited ? "Y" : "N";
            j["rebootRequired"]=true;
        }
        return j.dump();
    };
    Rp1GpclkRouteService client(command);
    assert(std::string(client.driverStatus()) == "inhibited");
    assert(calls == "status " && active == 0);
    calls.clear();
    Rp1GpclkRouteService display([&](const std::string &action) {
        assert(action == "status");
        auto reply = Json::parse(command(action));
        reply["outputInhibited"] = "N";
        reply["rebootRequired"] = false;
        return reply.dump();
    });
    for (active = 0; active <= 2; ++active) {
        generation = active;
        assert(std::string(display.driverStatus()) == (active == 0 ? "neutral" : active == 1 ? "gpio4" : "gpio20"));
    }
    active = generation = 0;
    inhibited = false;
    assert(std::string(client.driverStatus()) == "restart");
    inhibited = true;
    Rp1GpclkRouteService broken([](auto) { return "{}"; });
    assert(std::string(broken.driverStatus()) == "unresponsive");
    calls.clear();
    auto save = [&]{ calls += "save "; saved=true; };
    refuses([&]{client.start(5);});
    assert(calls.empty());
    assert(!client.start(4));
    assert(!client.start(4));
    assert(calls=="status gpio4 status ");
    refuses([&]{client.start(20);});
    refuses([&]{client.observe(4,true);});
    inhibited=false;
    assert(client.start(4));
    const auto first=client.observe(4,true);
    assert(client.observe(4,true)["generation"] > first["generation"]);
    refuses([&]{client.observe(20,true);});
    calls.clear();
    fail="remove";
    refuses([&]{client.change(4,20,save);});
    assert(!saved && calls=="status remove status " && active==1);
    fail.clear();
    calls.clear();
    client.change(4,20,save);
    assert(saved && calls=="status remove status gpio20 save " && active==2);
    saved=false;
    refuses([&]{client.change(4,0,save);});
    assert(!saved && active==2);
    fail="gpio4";
    refuses([&]{client.change(20,4,save);});
    assert(!saved && !active);
    fail.clear();
    refuses([&]{client.change(20,4,[]{throw std::runtime_error("disk full");});});
    assert(!active);
    client.start(20);
    client.change(20,0,save);
    assert(!active && saved);
    calls.clear();
    saved=false;
    Rp1GpclkRouteService uncertain([&](auto op){
        auto result=command(op);
        if (op=="gpio4") throw std::runtime_error("lost reply");
        return result;
    });
    refuses([&]{uncertain.change(0,4,save);});
    assert(!saved && active==1 && calls=="status gpio4 status ");
    client.change(4,0,save);
    auto valid=command("status");
    for (const auto &bad : {valid+"x",valid+std::string(1,'\0'),"{\"error\":1,"+valid.substr(1),std::string(2049,' ') + valid}) {
        Rp1GpclkRouteService malformed([&](auto){return bad;});
        refuses([&]{malformed.start(4);});
    }
    for (const auto &key : {"session","generation","overlay","error","route","flags","pair","outputInhibited","rebootRequired"}) {
        auto bad=Json::parse(valid);
        bad[key]=nullptr;
        Rp1GpclkRouteService malformed([&](auto){return bad.dump();});
        refuses([&]{malformed.start(4);});
        bad.erase(key);
        refuses([&]{malformed.start(4);});
    }
    for (const auto &key : {"session","generation","pair","outputInhibited"}) {
        active=0;
        saved=false;
        Rp1GpclkRouteService stale([&](auto op){
            auto status=Json::parse(command(op));
            if (op=="gpio4") {
                if (std::string(key)=="pair") status[key]="v1-"+std::string(64,'b');
                else if (std::string(key)=="outputInhibited") status[key]="Y";
                else status[key]=42;
            }
            return status.dump();
        });
        refuses([&]{stale.change(0,4,save);});
        assert(!saved);
    }
    Rp1GpclkRouteService missing([](auto)->std::string{
        throw std::system_error(std::make_error_code(std::errc::no_such_file_or_directory));
    });
    refuses([&]{missing.change(0,4,save);});
    assert(!saved);
    missing.change(4,0,save);
    assert(saved);
    std::cout<<"Optional RP1 client passed\n";
}
