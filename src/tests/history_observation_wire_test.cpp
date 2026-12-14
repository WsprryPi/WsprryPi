// SPDX-License-Identifier: MIT
#include "history_observation_protocol.hpp"
#include "history_observation_transport.hpp"
#include "json.hpp"

#include <cassert>
#include <chrono>
#include <iostream>
#include <limits>
#include <thread>

namespace {
using namespace wsprrypi::history;
using namespace std::chrono_literals;
using Json = nlohmann::json;
constexpr std::string_view executor = "123456789012345678901234567890ab";
constexpr std::string_view describe = R"({"contract":"wsprrypi.history-observation","major":1,"op":"describe"})";

Context simulated()
{
    Context context;
    context.frequency_nhz.value = 14'097'100'000'000'000ULL;
    context.profile.reason = Unavailable::NotApplicable;
    context.correction.reason = Unavailable::NotApplicable;
    return context;
}

void seed(Store &store, unsigned count)
{
    for (unsigned i = 0; i < count; ++i)
    {
        const auto generation = store.admit(simulated());
        assert(generation);
        store.started(generation);
        store.terminal(generation, {SourceOutcome::Complete, Cleanup::Confirmed}, true);
        const auto deadline = std::chrono::steady_clock::now() + 2s;
        while (store.snapshot().window.head.sequence < (i + 1) * 3)
        {
            assert(std::chrono::steady_clock::now() < deadline);
            std::this_thread::sleep_for(1ms);
        }
    }
}

Json call(Store &store, std::string_view body)
{
    return Json::parse(wire::dispatch(store, body));
}
Json request(std::string_view op)
{
    return {{"contract", "wsprrypi.history-observation"}, {"major", 1}, {"op", op}};
}

void invalid_typed_records()
{
    Record input{};
    input.sequence = 1;
    input.context = simulated();
    input.context.run = 1;
    input.context.backend = wsprrypi::BackendKind::RPI_CLOCK_GPIO;
    input.context.profile.reason = Unavailable::NotCaptured;
    const auto invalid = [&](auto change) {
        Record changed = input;
        change(changed);
        const auto encoded = wire::encode(changed,executor);
        assert(encoded.replacement == Loss::InvalidObservation);
        assert(Json::parse(encoded.payload)["loss"]["reason"] == "observation_invalid");
    };
    invalid([](auto& r) { r.context.correction.value.emplace().input_ppm = std::numeric_limits<double>::quiet_NaN(); });
    invalid([](auto& r) { r.context.accepted_observed.monotonic = ClockReading{100,0}; });
    invalid([](auto& r) { r.context.frequency_nhz.value = 0; });
    invalid([](auto& r) { r.context.profile.value = wsprrypi::HardwareProfile::SI5351; });
    invalid([](auto& r) { r.kind = RecordKind::Terminal; r.terminal.selector = {Selector::Selected,28,true}; });
    invalid([](auto& r) {
        auto& wspr = r.context.wspr.value.emplace();
        wspr.alternate_call.reason = wspr.call_hash.reason = Unavailable::NotApplicable;
        wspr.payload50.value = std::uint64_t{1} << 50;
    });
}

void replay_rejection()
{
    Store store(executor);
    auto read = request("read");
    read["position"] = call(store, describe)["window"]["head"];
    auto invalid = simulated();
    invalid.wspr.value.emplace().callsign.value.emplace().length = 18;
    const auto generation = store.admit(invalid);
    assert(generation);
    const auto deadline = std::chrono::steady_clock::now() + 2s;
    while (store.snapshot().status == SnapshotStatus::Pending)
    {
        assert(std::chrono::steady_clock::now() < deadline);
        std::this_thread::sleep_for(1ms);
    }
    const auto page = call(store, read.dump());
    const auto &coverage = page["coverage"];
    assert(page["records"].size() == 1 && page["records"][0]["loss"]["reason"] == "observation_invalid");
    assert(coverage["state"] == "known_loss" && coverage["loss_epoch"] == "1" &&
           coverage["range"] == "sequenced");
    assert(call(store, read.dump()) == page);
    assert(call(store, describe)["coverage"] == coverage);
    const auto snapshot = call(store, request("snapshot").dump());
    assert(snapshot["coverage"] == coverage && snapshot["reason"] == "baseline_uncertain");

    read["position"] = page["next"];
    assert(call(store, read.dump())["coverage"] == coverage);
}

void protocol()
{
    Store store(executor);
    const auto descriptor = call(store, describe);
    assert(descriptor["kind"] == "descriptor" && descriptor["executor_id"] == executor &&
           descriptor["limits"]["request_wire_bytes"] == 8192 && descriptor["sources"].size() == 4);
    const auto oldest = descriptor["window"]["oldest_start"];
    auto read = request("read");
    read["position"] = oldest;
    auto page = call(store, read.dump());
    assert(page["records"].empty() && page["next"] == oldest && page["more"] == false);

    seed(store, 17);
    page = call(store, read.dump());
    assert(page["records"].size() == 32 && page["more"] == true && call(store, read.dump()) == page);
    const auto &terminal = page["records"][2]["terminal"];
    assert(terminal["outcome"] == "complete" && terminal["cleanup"] == "confirmed");
    assert(terminal["context"]["trust"] == "software_fixture");
    assert(terminal["context"]["frequency"]["value"]["nhz"] == "14097100000000000");
    read["position"] = page["next"];
    const auto end = call(store, read.dump());
    assert(end["records"].size() == 19 && end["more"] == false && end["next"] == end["window"]["head"]);
    const auto snapshot = call(store, request("snapshot").dump());
    assert(snapshot["state"] == "ready" && snapshot["active"].empty() &&
           snapshot["window"]["head"] == end["window"]["head"]);

    const auto refusal = [&](std::string_view body, std::string_view reason) {
        const auto reply = call(store, body);
        assert(reply["kind"] == "error" && reply["reason"] == reason && !reply.contains("next"));
    };
    refusal(R"({"contract":"wsprrypi.history-observation","major":1,"op":"read"})", "invalid_request");
    refusal(R"({"contract":"wsprrypi.history-observation","major":1,"op":"describe","\u006fp":"snapshot"})", "invalid_json");
    refusal(std::string(describe) + '\0' + "hidden", "invalid_json");
    auto version = request("describe");
    version["major"] = 1.0;
    refusal(version.dump(), "invalid_request");
    version["major"] = 99;
    refusal(version.dump(), "unsupported_version");
    refusal(request("execute").dump(), "unsupported_operation");
    read["position"] = std::string(wire::position_bytes + 1, '0');
    refusal(read.dump(), "invalid_position");
    read["position"] = "wrong";
    refusal(read.dump(), "invalid_position");
    std::string full(describe);
    full.resize(wire::request_wire_bytes - wire::header_bytes, ' ');
    assert(call(store, full)["kind"] == "descriptor");
    full += ' ';
    refusal(full, "malformed_frame");

    auto cursor = oldest.get<std::string>();
    cursor[10] = '1';
    read["position"] = cursor;
    assert(call(store, read.dump())["reason"] == "policy_changed");
    cursor = oldest.get<std::string>();
    cursor.back() = 'f';
    cursor[62] = 'f';
    read["position"] = cursor;
    assert(call(store, read.dump())["reason"] == "position_future");
    Store restarted(executor);
    read["position"] = oldest;
    const auto reset = call(restarted, read.dump());
    assert(reset["kind"] == "resync" && reset["reason"] == "boot_changed" && !reset.contains("next"));
    store.note_loss();
    assert(call(store, request("snapshot").dump())["state"] == "retry");
}
}

int main(int argc, char **argv)
{
    if (argc == 2 && std::string_view(argv[1]) == "--examples")
    {
        Store store(executor);
        const auto descriptor = call(store, describe);
        auto replay = request("read");
        replay["position"] = descriptor["window"]["oldest_start"];
        seed(store, 17);
        std::cout << descriptor.dump() << '\n'
                  << wire::dispatch(store, request("snapshot").dump()) << '\n'
                  << wire::dispatch(store, replay.dump()) << '\n'
                  << wire::dispatch(store, request("query").dump()) << '\n';
        store.note_loss();
        std::cout << wire::dispatch(store, request("snapshot").dump()) << '\n';
        Store restarted(executor);
        std::cout << wire::dispatch(restarted, replay.dump()) << '\n';
        return 0;
    }
#ifdef __linux__
    if (argc == 4 && std::string_view(argv[1]) == "--serve")
    {
        try
        {
            Store store(executor);
            seed(store, 90);
            ObservationServer server(store, {argv[2], argv[3]});
            std::cout << "ready" << std::endl;
            std::cin.get();
            return 0;
        }
        catch (const StartupError &error)
        {
            std::cout << error.what() << std::endl;
            return 2;
        }
    }
#endif
    if (argc != 1)
        return 2;
    protocol();
    invalid_typed_records();
    replay_rejection();
    std::cout << "History observation wire contract passed\n";
}
