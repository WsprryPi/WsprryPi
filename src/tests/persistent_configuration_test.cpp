// SPDX-License-Identifier: MIT
#include "application_storage/persistent_configuration.hpp"
#include "pi_band_selector_profile.hpp"
#include <cassert>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <source_location>
#include <unistd.h>

using namespace wsprrypi;
namespace {
using Json = nlohmann::json;
template<class Function> void refuses(Function action, std::source_location location = std::source_location::current()) {
    bool caught = false;
    try { action(); } catch (const StateStorageError &) { caught = true; }
    if (!caught) {
        std::cerr << "Expected refusal at " << location.file_name() << ':' << location.line() << '\n';
        std::abort();
    }
}
Json native_configuration(const char *path) {
    std::ifstream source(path); assert(source);
    Json vectors; source >> vectors;
    for (const auto &item : vectors.at("cases"))
        if (item.at("name") == "Pi closed structural save") return item.at("value").at("candidate").at("configuration");
    throw std::runtime_error("Current production Pi configuration vector is required");
}
void controller() {
    const Json source{{"Operation", {{"Web Port", 32001}, {"Socket Port", 32002}}}};
    const PrivateConfiguration policy{true, SavedNetworkSafety::Enforced, false, false};
    const auto encoded = encode_persistent_configuration(source, policy, StateRole::Controller);
    const auto decoded = decode_persistent_configuration(encoded, StateRole::Controller);
    assert(decoded.configuration == source && decoded.private_settings == policy);
    refuses([&] { decode_persistent_configuration(encoded, StateRole::Pi); });
    refuses([&] { encode_persistent_configuration(source,
        {true, SavedNetworkSafety::Enforced, true, false}, StateRole::Controller); });
    auto invalid = source;
    invalid["Operation"]["Socket Port"] = 32001;
    refuses([&] { encode_persistent_configuration(invalid, policy, StateRole::Controller); });
    invalid["Operation"]["Socket Port"] = "32002";
    refuses([&] { encode_persistent_configuration(invalid, policy, StateRole::Controller); });
    invalid["Operation"]["Socket Port"] = 80;
    refuses([&] { encode_persistent_configuration(invalid, policy, StateRole::Controller); });
    auto document = Json::parse(encoded);
    for (const auto &bad : {Json{{"extra", true}}, Json{{"schema", "local-settings/2"}},
             Json{{"private", {{"debug_logging", "true"}, {"network_safety", "enforced"}}}},
             Json{{"private", {{"debug_logging", true}, {"network_safety", "unknown"}}}}}) {
        auto changed = document; changed.update(bad);
        refuses([&] { decode_persistent_configuration(changed.dump(), StateRole::Controller); });
    }
    auto duplicate = encoded;
    duplicate.insert(1, "\"schema\":\"local-settings/1\",");
    refuses([&] { decode_persistent_configuration(duplicate, StateRole::Controller); });
    duplicate = encoded;
    const std::string operation_marker = "\"Operation\":{";
    const auto operation_position = duplicate.find(operation_marker); assert(operation_position != std::string::npos);
    duplicate.insert(operation_position + operation_marker.size(), "\"Web Port\":32001,");
    refuses([&] { decode_persistent_configuration(duplicate, StateRole::Controller); });
    refuses([&] { decode_persistent_configuration(std::string(SqliteStateStore::maximum_record_bytes + 1, ' '), StateRole::Controller); });
    document["private"]["allow_unqualified_frequency"] = false;
    refuses([&] { decode_persistent_configuration(document.dump(), StateRole::Controller); });
}
void selector_profiles(const Json &configuration) {
    using namespace pi_selector;
    const Json ptt = saved_ptt(configuration);
    auto profile = draft();
    assert(decode(profile, ptt).preparation_ms() == 800);
    PrivateConfiguration settings{};
    const auto encoded = [&](const Json &candidate) {
        settings.band_selector = candidate;
        return encode_persistent_configuration(configuration, settings, StateRole::Pi);
    };
    assert(decode_persistent_configuration(encoded(profile), StateRole::Pi).private_settings.band_selector == profile);
    profile["route"] = "i2c";
    refuses([&]{ encoded(profile); });
    profile["adapter"] = {{"bus",1}};
    profile["speed"] = {{"adapter",profile.at("adapter")},{"source","declared"},{"hz",100000}};
    profile["address"] = 32;
    profile["idle"] = 0;
    profile["inversion_mask"] = 0x55;
    profile["binary"]["20m"] = 0;
    profile["binary"]["30m"] = 0;
    profile["release_ms"] = 1000;
    profile["settle_ms"] = 300;
    const std::array<double,2> frequencies{14097100,10140200};
    for (auto board : {"logic","relay"}) {
        profile["board"] = board;
        profile["mode"] = "simple";
        profile["confirmation"] = confirmation_for(profile, ptt);
        for (int channel=0; channel<8; ++channel) {
            profile["simple"]["20m"] = profile["simple"]["30m"] = channel;
            const auto parsed = decode(profile, ptt);
            assert(parsed.resolve(frequencies) == 1u << channel);
            assert(parsed.port_byte(*parsed.resolve(frequencies)) == ((1u << channel) ^ 0x55));
        }
        profile["mode"] = "binary";
        for (int pattern : {0,5,255}) {
            profile["binary"]["20m"] = profile["binary"]["30m"] = pattern;
            auto stored = Json::parse(encoded(profile));
            assert(stored.at("configuration") == configuration);
            auto parsed = decode(stored.at("private").at("band_selector"), ptt);
            assert(parsed.resolve(frequencies) == pattern && parsed.preparation_ms() == 2000);
            assert(!parsed.resolve({}));
        }
    }
    for (auto bad : {Json(true), Json(1.5), Json(-1), Json(256), Json("0"), Json(UINT64_MAX)}) {
        auto candidate = profile;
        candidate["binary"]["30m"] = bad;
        refuses([&]{ encoded(candidate); });
    }
    for (const auto &patch : {Json{{"chip","xl9535"}}, Json{{"address",56}}, Json{{"extra",0}},
                              Json{{"settle_ms",301}}, Json{{"dwell_ms",1}}, Json{{"idle",nullptr}},
                              Json{{"adapter",{{"bus",2}}}}, Json{{"confirmation",nullptr}}}) {
        auto candidate = profile; candidate.update(patch);
        refuses([&]{ encoded(candidate); });
    }
    auto missing = profile;
    missing.erase("simple");
    refuses([&]{ encoded(missing); });
    profile["chip"]="pcf8574a"; profile["address"]=63;
    profile["confirmation"] = confirmation_for(profile, ptt);
    assert(!encoded(profile).empty());
    profile["binary"]["20m"] = nullptr;
    bool refused = false;
    try { decode(profile, ptt).resolve(frequencies); } catch (const std::invalid_argument &) { refused = true; }
    assert(refused);
    profile["binary"]["20m"] = 0;
    refused = false;
    try { decode(profile, ptt).resolve(frequencies); } catch (const std::invalid_argument &) { refused = true; }
    assert(refused);
    auto stale = ptt;
    stale["active_high"] = !ptt.at("active_high").get<bool>();
    profile["confirmation"] = confirmation_for(profile, stale);
    refuses([&]{ encoded(profile); });
}
void native_and_database(const char *path) {
    auto source = native_configuration(path);
    source["Si5351"]["Adapter Identity"] = "";
    source["Si5351"]["TX Output"] = "CLK2";
    source["CW"]["Fade Shape"] = "raised_cosine";
    source["CW"]["Fade In Ms"] = 27;
    source["CW"]["Fade Out Ms"] = 31;
    source["CW"]["Fade Slice Ms"] = 2;
    source["CW"]["Message"] = "Custom snowman ☃";
    source["Operation"]["Web Port"] = 32001;
    source["Operation"]["Socket Port"] = 32002;
    const auto saved = source;
    source["Meta"] = {{"Use INI", true}, {"INI Filename", "/private/not-a-live-setting"}, {"TX Iterations", 37}};
    source["Platform"] = {{"Observation", "not-saved"}};
    source["Si5351"]["Unknown Field"] = "not-saved";
    const PrivateConfiguration policy{true, SavedNetworkSafety::InsecureDisabled, true, true, true, 27};
    const auto encoded = encode_persistent_configuration(source, policy, StateRole::Pi);
    const auto decoded = decode_persistent_configuration(encoded, StateRole::Pi);
    assert(decoded.configuration == saved && decoded.private_settings == policy);
    assert(encoded.find("not-saved") == std::string::npos && encoded.find("not-a-live-setting") == std::string::npos);
    assert(decoded.configuration["Si5351"]["TX Output"] == "CLK2" && decoded.configuration["CW"]["Fade Slice Ms"] == 2);
    auto missing = source; missing["CW"].erase("Fade Slice Ms");
    refuses([&] { encode_persistent_configuration(missing, policy, StateRole::Pi); });
    auto invalid = Json::parse(encoded); invalid["configuration"]["CW"]["Fade Slice Ms"] = "2";
    refuses([&] { decode_persistent_configuration(invalid.dump(), StateRole::Pi); });
    invalid = Json::parse(encoded); invalid["configuration"]["Si5351"]["TX Output"] = "CLK9";
    refuses([&] { decode_persistent_configuration(invalid.dump(), StateRole::Pi); });
    invalid = Json::parse(encoded); invalid["configuration"]["Unknown"] = Json::object();
    refuses([&] { decode_persistent_configuration(invalid.dump(), StateRole::Pi); });
    char pattern[] = "/tmp/wsprrypi-configuration-store-XXXXXX";
    const auto root = mkdtemp(pattern); assert(root);
    const std::string directory = std::filesystem::canonical(root).string();
    struct Cleanup { std::string directory; ~Cleanup() { std::filesystem::remove_all(directory); } } cleanup{directory};
    {
        SqliteStateStore store(directory, std::string(32, 'a'), StateRole::Pi, StateOpen::CreateNew);
        refuses([&] { configuration_from_snapshot(store.snapshot(), StateRole::Pi); });
        store.commit("0", {{StateRecord::Configuration, encoded}, {StateRecord::Operations, "existing durable receipt"}});
    }
    SqliteStateStore restarted(directory, std::string(32, 'a'), StateRole::Pi, StateOpen::Existing);
    const auto snapshot = restarted.snapshot();
    assert(configuration_from_snapshot(snapshot, StateRole::Pi) == decoded);
    assert(snapshot.records.at(StateRecord::Operations) == "existing durable receipt");
}
}
int main(int argc, char **argv) {
    assert(argc == 2);
    controller();
    selector_profiles(native_configuration(argv[1]));
    native_and_database(argv[1]);
    std::cout << "Persistent configuration: current closed fields, advanced/private values, role isolation and SQLite roundtrip passed\n";
}
